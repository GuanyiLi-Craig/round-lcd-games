# Filtering the QMI8658 for game input

Raw readings can't steer a game. Each section gives the problem, numbers measured on this board,
and the code that fixes it. Gap Glider's `sample()` and the arrow app (rpi-epaper repo,
`pico-1.28inch-round-lcd/pico/arrow.py`) are the working versions.

## What's wrong with the raw data

| Problem | Measured on this board | Effect if ignored |
|---|---|---|
| Accelerometer noise | 0.07 deg SD flat on a table; about 2 deg per reading when held upright in a hand | jittery steering |
| Accelerometer sees motion, not just gravity | a shake reads 1-6 g | the "angle" jumps whenever the hand moves |
| Accelerometer scale/offset | about 1.13 g at rest instead of 1 g | fixed limits like "0.8-1.2 g" reject good data |
| Gyro offset | about 2.4 deg/s on Y when perfectly still | integrated, it drifts 144 deg a minute |
| Gyro offset changes | slowly, with temperature | drift returns after a few minutes |
| Hand tremor | a few deg/s, always | "level" measured during movement is wrong |

So: **gyro for speed and smoothness, accelerometer only to stop the drift, and measure the
sensor's own offsets instead of trusting the datasheet.**

## 1. Angle from the accelerometer

The accelerometer at rest measures the push opposite gravity (points up, 1 g). On this board
screen-up is -X and out-of-screen is -Z, so:

```python
def acc_angle(ax, az):
    """Degrees the top edge is raised: 0 = flat, 90 = upright, >90 = leaning back past upright."""
    return math.degrees(math.atan2(-ax, -az))
```

- Use `atan2` of two axes, not `asin(ax / g)`: it works in every quadrant and doesn't need the
  true magnitude of g.
- For side-to-side tilt (right edge raised) use the screen-right axis instead:
  `math.degrees(math.atan2(-ay, -az))`. The same filter below applies with the gyro's X axis.
- For turning the board in its own plane like a steering wheel (held up, facing the player):
  `math.degrees(math.atan2(ay, -ax))`, 0 when upright, growing clockwise as the player sees it;
  the gyro's **+Z** reads the same clockwise turn. Gravity only says something about this turn
  when the board is held up, so weight the correction by the share of gravity across the screen,
  `upright = (ax*ax + ay*ay) / (ax*ax + ay*ay + az*az)`: skip it below ~0.15 (flat on a table:
  tell the player to hold it up) and scale `k` by `min(1, 2 * upright)`. See Knife Edge.
- **Check signs on the board** before trusting a formula: print the angle and the gyro value
  while tipping the board by hand; tipping one way must make both the angle go up and the
  integrated gyro go up. Flip a sign if not.

## 2. Wrap angles

Angles near ±180 (board leaning far back) jump by 360 between two readings. Wrap every
difference and every stored angle:

```python
def wrap(deg):
    return (deg + 180) % 360 - 180
```

Use `wrap(a - b)` whenever subtracting angles (filter error, tilt relative to level).

## 3. Measure the offsets at start-up

```python
def _rest():
    """Gyro offset and gravity magnitude, from ~0.3 s of readings."""
    n, gy_sum, g2_sum = 0, 0, 0
    for _ in range(60):
        r = imu.read_raw()
        gy_sum += r[4]
        g2_sum += r[0] * r[0] + r[1] * r[1] + r[2] * r[2]
        n += 1
        time.sleep_ms(5)
    return gy_sum / n, g2_sum / n          # gyro offset (counts), |a|^2 at rest (counts^2)
```

- The board may be moving at power-up, so measure again during the countdown using only steady
  samples (section 6), and keep the start-up value if there weren't enough.
- For a stricter calibration (an app that needs it, like the arrow), record min and max of each
  gyro axis over ~0.8 s and retry (up to a few times) if any axis spans more than ~25 deg/s:
  the board was being turned.
- For long sessions, let the offset follow slow drift while the board is still:
  `if all(abs(w) < 3 * GYRO_LSB_PER_DPS for w in rates): bias += 0.002 * (raw - bias)`.

## 4. Complementary filter (the core)

Integrate the gyro every read; pull the result gently towards the accelerometer angle, and only
when the accelerometer is believable (its magnitude is near its resting value).

```python
ACC_TRUST = 0.4       # seconds for the accelerometer to correct the gyro
G_TOLERANCE = 0.25    # trust the accelerometer while |a| is within ~25% of its resting value

def sample():
    global pitch, _t_last
    ax, ay, az, gx, gy, gz = imu.read_raw()
    now = time.ticks_us()
    dt = min(time.ticks_diff(now, _t_last) / 1e6, 0.05)   # clamp: never integrate a long gap
    _t_last = now
    pitch -= (gy - gyro_bias) / GYRO_LSB_PER_DPS * dt     # minus: tipping the top up reads -gy here
    g2 = (ax * ax + ay * ay + az * az) / g2_rest           # 1.0 at rest
    if abs(g2 - 1) < 2 * G_TOLERANCE:                      # skip while the board is jerked around
        pitch += min(1.0, dt / ACC_TRUST) * wrap(acc_angle(ax, az) - pitch)
    pitch = wrap(pitch)
    return gy, abs(gx) + abs(gy) + abs(gz)                 # raw rate, and total motion for "steady"
```

Tuning:
- `ACC_TRUST` smaller (0.2 s) = less drift but more hand jitter comes through; larger (1 s) =
  smoother but a gyro offset error leaves a bigger standing error (offset x ACC_TRUST).
- The gate compares with the *measured* resting magnitude (`g2_rest`), because this sensor reads
  1.13 g; a fixed 0.8-1.2 g window would throw away most good readings.
- Call `sample()` often: every loop and as the `between` callback of `lcd.show` (about every 5 ms).
  Reading once per 30 ms frame loses fast turns and makes `dt` coarse.
- `dt` is in seconds from `ticks_us`; keep `ticks_diff` (it handles wraparound).

## 5. Turning flat on a table (heading)

There's no compass, so heading comes from the gyro alone and drifts slowly. To make it work at
any tilt, take the gyro rate about the vertical (projected onto a slow-filtered gravity vector),
and integrate with the trapezoid rule:

```python
grav[i] += 0.02 * (a[i] - grav[i])                  # slow low-pass: "up" in board coordinates
w = [g[i] - bias[i] for i in range(3)]
rate = (w[0] * grav[0] + w[1] * grav[1] + w[2] * grav[2]) / norm(grav) * GYRO_RAD
heading += 0.5 * (rate + prev_rate) * dt
prev_rate = rate
```

Let the player re-zero it (RESET, or a shake) since it drifts over minutes.

## 6. "Is the board steady?"

Sum of absolute gyro rates, with the offset left in (it's small next to the threshold):

```python
STEADY_DPS = 25.0
steady = (abs(gx) + abs(gy) + abs(gz)) < STEADY_DPS * GYRO_LSB_PER_DPS
```

Use it to show "hold still" during calibration, to pick the samples used for the gyro offset,
and to decide when to accept "level".

## 7. Level and the control mapping

- At the start of each countdown, set the angle straight from a few averaged accelerometer
  readings (`reset_pitch()` / `reset_roll()`): the crash and the restart shake leave the filter off.
- Level = average filtered angle over the countdown's last 1.5 s (hands have settled, and it's
  how the player holds the board as the round starts),
  averaged as `wrap(pitch - ref)` offsets around a reference so ±180 can't break the average.
- `tilt = wrap(pitch - level)`; flip the sign with an `INVERT` setting if the game needs it.
- Position control: `target = clamp(tilt / MAX_TILT, -1.15, 1.15) * range`, then
  `pos += (target - pos) * min(1, dt * FOLLOW)`. No dead zone is needed: holding still holds the
  position. A dead zone with speed control hides small errors but makes fine control impossible.
- Measured result in Gap Glider with the board at rest: 0.09 deg of change over 8 s, about 1 px of
  movement with `MAX_TILT = 16`.

## 8. Shakes as buttons

A shake is the accelerometer minus its slow average (that removes gravity, at any angle):

```python
grav[i] += 0.03 * (r[i] - grav[i])                   # per read, reads every ~5 ms
jolt = sqrt(sum((r[i] - grav[i]) ** 2)) / ACC_LSB_PER_G   # in g
```

Measured: holding still < 0.15 g; gentle shaking 0.8-2.8 g; hard shaking 3-6 g.

Count strokes with hysteresis so one long jolt counts once: a stroke starts when `jolt` rises
above 0.8 g while armed; re-arm when it falls below `max(0.25, 0.4 * peak)`. Require 3 strokes
within 1.5 s, and ignore everything for ~0.8 s after the screen appears (the crash and the
player's grip change produce jolts). See `wait_for_shake()` in Gap Glider. A simulated shake must
be smooth (a sine), not a square wave, or it never drops below the re-arm level.

## 9. Check it on the board

Run a small script with `python3 tools/pyb.py run check.py 30` that imports the game module
(it must not auto-start) and reports, with the board lying still:

```python
import time, game
t0 = time.ticks_ms(); lo = hi = game.pitch
print("gyro offset %.1f counts, rest %.3f g" % (game.gyro_bias, game.g2_rest ** 0.5 / 8192))
while time.ticks_diff(time.ticks_ms(), t0) < 8000:
    game.sample(); lo = min(lo, game.pitch); hi = max(hi, game.pitch); time.sleep_ms(5)
print("range %.2f deg over 8 s" % (hi - lo))
```

Good: under ~0.2 deg over 8 s. Then hand the board to a person (or the simulator's autopilot) for
the moving test: hold an angle (the thing must stop), sweep slowly (it must follow smoothly, no
lag over ~0.1 s), shake (nothing should jump in angle, and the shake detector should fire).

## Pitfalls seen in this repo

- Speed control relative to a "level" measured while the hand moved: constant drift, read by
  players as controls that sometimes don't work.
- A fixed |a| gate (0.8-1.2 g) on a sensor that rests at 1.13 g: the accelerometer correction
  silently switched off in some grips.
- Angles not wrapped: a jump of 360 deg near ±180.
- Reading the sensor once per frame instead of between display strips.
- Square-wave simulated shakes that never re-arm the stroke counter.
