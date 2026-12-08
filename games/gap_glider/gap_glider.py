"""Gap Glider: a tilt-controlled side-scroller for the round 1.28" board.

The bird always sits in the middle of the screen; blocks scroll in from the right and the whole
world (blocks, stars, ceiling, floor) moves up or down past the bird. Tip the top edge of the
board up to climb and down to sink (flip with INVERT). The bird's height follows the tilt
directly: hold an angle and it stays at that height, tip MAX_TILT degrees and it reaches the
ceiling or the ground. Get through the gaps without touching the spiky ceiling or the ground.

Each round starts with a 3-2-1 countdown: hold the board at a comfortable angle, because that
angle becomes "level" for the round. A crash blows the bird up; the score stays on screen until
you shake the board, which sets off a BOOM and starts the next round. The best score is kept
in gap_glider_best.txt.
"""
import math
import random
import time
import array
import framebuf
from machine import Pin, I2C
from gc9a01 import WIDTH, HEIGHT, rgb
from screen import lcd, buf, fb, Idle, BRIGHT, SLEEP_POLL_MS
from qmi8658 import QMI8658, GYRO_LSB_PER_DPS, ACC_LSB_PER_G

# Controls
INVERT = True         # True: tip the top edge up to climb; False: tip it down to climb
MAX_TILT = 16.0       # degrees from level that take the bird all the way to the ceiling or ground
FOLLOW = 14.0         # 1/s: how quickly the bird catches up with the tilt (higher = snappier)

# Difficulty goes up in levels: level 2 at 15 points, level 3 at 30, and so on up to MAX_LEVEL.
# After that the game stays at that speed and just keeps counting the score.
POINTS_PER_LEVEL = 15
MAX_LEVEL = 5
SPEED_START = 70.0    # px/s scroll speed at level 1
SPEED_STEP = 20.0     # px/s faster per level (level 5: 150 px/s)
GAP_START = 86        # px, opening between top and bottom block at level 1
GAP_STEP = 6          # px narrower per level (level 5: 62 px)
SPACING = 125         # px between blocks
DRIFT = 70            # max px the next gap moves up or down from the previous one
MIN_SHIFT = 28        # min px it moves, so openings rarely line up at the same height
BLOCK_W = 34
WORLD_TOP = -150      # ceiling height (world px; the bird starts at 0, the screen is 240 tall)
WORLD_BOTTOM = 150    # floor

CX, CY = WIDTH // 2, HEIGHT // 2
BIRD_R = 9

SKY = rgb(16, 22, 46)
STAR = rgb(80, 95, 140)
STAR2 = rgb(150, 165, 210)
BLOCK = rgb(120, 70, 190)
BLOCK_HI = rgb(185, 140, 245)
BLOCK_LO = rgb(70, 35, 120)
CAP = rgb(240, 170, 60)
BODY = rgb(255, 205, 40)
WING = rgb(235, 150, 20)
BEAK = rgb(255, 110, 50)
WHITE = rgb(255, 255, 255)
BLACK = rgb(0, 0, 0)
TEXT = rgb(230, 235, 250)
DIM = rgb(140, 150, 185)
RED = rgb(255, 60, 60)
ROCK = rgb(60, 62, 80)
ROCK_HI = rgb(110, 115, 140)
DIRT = rgb(120, 78, 40)
DIRT_LO = rgb(90, 56, 28)
GRASS = rgb(70, 190, 80)
PANEL = rgb(22, 26, 54)
EDGE = rgb(46, 56, 100)

imu = QMI8658(I2C(1, scl=Pin(7), sda=Pin(6), freq=400_000))

# ---------------------------------------------------------------- input


# On this board screen-up is the IMU's -X axis, screen-out is -Z and screen-right is -Y.
# The tilt angle is the gyro's turn rate about screen-right, integrated, with the
# accelerometer slowly pulling it back so it can't drift. The accelerometer alone is too
# noisy for steering (hand shake, and ~2 degrees of jitter per reading when held upright).
ACC_TRUST = 0.4       # seconds for the accelerometer to correct the gyro
G_TOLERANCE = 0.25    # accept the accelerometer while |a| is within 25% of its resting value


def acc_angle(ax, az):
    """Degrees the top edge is raised: 0 = flat, 90 = upright, >90 = leaning back past upright."""
    return math.degrees(math.atan2(-ax, -az))


def wrap(deg):
    """-180..180, so an angle near +-180 (board leaning far back) never jumps by 360."""
    return (deg + 180) % 360 - 180


def _rest():
    """Gyro offset and gravity magnitude, from ~0.3 s of readings. This IMU reads about
    2.4 dps on its Y axis when still, and about 1.13 g rather than 1 g, so both are measured."""
    n, gy_sum, g2_sum = 0, 0, 0
    for _ in range(60):
        r = imu.read_raw()
        gy_sum += r[4]
        g2_sum += r[0] * r[0] + r[1] * r[1] + r[2] * r[2]
        n += 1
        time.sleep_ms(5)
    return gy_sum / n, g2_sum / n


_r = imu.read_raw()
pitch = acc_angle(_r[0], _r[2])
gyro_bias, g2_rest = _rest()
_t_last = time.ticks_us()


def sample():
    """Read the IMU once and update `pitch`. Called often, including while a frame is sent."""
    global pitch, _t_last
    ax, ay, az, gx, gy, gz = imu.read_raw()
    now = time.ticks_us()
    dt = min(time.ticks_diff(now, _t_last) / 1e6, 0.05)
    _t_last = now
    pitch -= (gy - gyro_bias) / GYRO_LSB_PER_DPS * dt
    g2 = (ax * ax + ay * ay + az * az) / g2_rest
    if abs(g2 - 1) < 2 * G_TOLERANCE:   # skip the correction while the board is being jerked around
        pitch += min(1.0, dt / ACC_TRUST) * wrap(acc_angle(ax, az) - pitch)
    pitch = wrap(pitch)
    return gy, abs(gx) + abs(gy) + abs(gz)

def reset_pitch():
    """Start the angle afresh from the accelerometer. Shaking the board to restart (and the
    crash before it) can leave the filtered angle off, so every countdown starts from here."""
    global pitch, _t_last
    sx = sz = 0
    for _ in range(8):
        r = imu.read_raw()
        sx += r[0]
        sz += r[2]
        time.sleep_ms(2)
    pitch = acc_angle(sx, sz)
    _t_last = time.ticks_us()

# ---------------------------------------------------------------- big text

_glyphs = {}


def _pixels(s):
    w = len(s) * 8
    b = bytearray(w)
    framebuf.FrameBuffer(b, w, 8, framebuf.MONO_VLSB).text(s, 0, 0, 1)
    return [(x, y) for x in range(w) for y in range(8) if (b[x] >> y) & 1], w


def text(s, cx, y, color, scale=1):
    """Text centred on cx, scaled up by drawing each font pixel as a square."""
    if scale == 1:
        fb.text(s, cx - len(s) * 4, y, color)
        return
    if s not in _glyphs:
        if len(_glyphs) > 24:
            _glyphs.clear()
        _glyphs[s] = _pixels(s)
    px, w = _glyphs[s]
    x0 = cx - w * scale // 2
    for x, yy in px:
        fb.fill_rect(x0 + x * scale, y + yy * scale, scale, scale, color)

# ---------------------------------------------------------------- round-screen helpers

# Points every 3 degrees around the circle, clockwise from the top (0 = 12 o'clock).
_RIM_SIN = [math.sin(math.radians(a)) for a in range(0, 360, 3)]
_RIM_COS = [math.cos(math.radians(a)) for a in range(0, 360, 3)]


def rim_dots(i0, i1, r, size, color):
    """Dots on a circle of radius r for rim steps i0..i1-1 (each step is 3 degrees)."""
    h = size // 2
    for i in range(i0, i1):
        fb.fill_rect(CX + int(r * _RIM_SIN[i]) - h, CY - int(r * _RIM_COS[i]) - h, size, size, color)


def progress_ring(frac, color):
    """A ring of dots that fills clockwise from 12 o'clock, frac 0..1."""
    rim_dots(0, 120, 113, 3, EDGE)
    rim_dots(0, int(120 * max(0.0, min(1.0, frac))), 113, 5, color)


def bezel():
    """Thin frame along the edge of the glass, so the scene doesn't just stop at the circle."""
    fb.ellipse(CX, CY, 119, 119, EDGE)
    fb.ellipse(CX, CY, 118, 118, EDGE)


def pill(cx, y, w, h, color):
    """Rounded badge, w wide and h tall, centred on cx."""
    r = h // 2
    fb.fill_rect(cx - w // 2 + r, y, w - 2 * r, h, color)
    fb.ellipse(cx - w // 2 + r, y + r, r, r, color, True)
    fb.ellipse(cx + w // 2 - r, y + r, r, r, color, True)


# Altitude gauge on the left edge: from 10 o'clock (ceiling) down to 8 o'clock (ground).
_GAUGE_TOP, _GAUGE_BOTTOM = 100, 80       # rim steps: 300 and 240 degrees


def altitude_gauge(cam):
    rim_dots(_GAUGE_BOTTOM, _GAUGE_TOP + 1, 110, 3, EDGE)
    frac = (cam - WORLD_TOP) / (WORLD_BOTTOM - WORLD_TOP)       # 0 = ceiling, 1 = ground
    frac = max(0.0, min(1.0, frac))
    a = math.radians(300 - 60 * frac)
    x, y = CX + int(110 * math.sin(a)), CY - int(110 * math.cos(a))
    danger = frac < 0.12 or frac > 0.88
    fb.ellipse(x, y, 4, 4, RED if danger else BODY, True)

# ---------------------------------------------------------------- scenery

stars = [(random.randrange(WIDTH), random.randrange(HEIGHT), random.random() < 0.3) for _ in range(34)]


def draw_sky(scroll, cam):
    fb.fill(SKY)
    for x, y, bright in stars:
        k = 0.5 if bright else 0.25           # brighter stars are "closer" and move faster
        sx = int(x - scroll * k) % WIDTH
        sy = int(y - cam * k) % HEIGHT
        if bright:
            fb.fill_rect(sx, sy, 2, 2, STAR2)
        else:
            fb.pixel(sx, sy, STAR)


def draw_block(x, top, bottom):
    """One column of blocks with an opening between screen rows top..bottom."""
    x = int(x)
    if top > 0:
        _column(x, 0, top)
        for sy in range(top - 26, 0, -18):      # brick seams, measured from the opening
            fb.hline(x + 4, sy, BLOCK_W - 8, BLOCK_LO)
        fb.fill_rect(x - 2, top - 8, BLOCK_W + 4, 8, CAP)
    if bottom < HEIGHT:
        _column(x, bottom, HEIGHT)
        for sy in range(bottom + 26, HEIGHT, 18):
            fb.hline(x + 4, sy, BLOCK_W - 8, BLOCK_LO)
        fb.fill_rect(x - 2, bottom, BLOCK_W + 4, 8, CAP)


def _column(x, y0, y1):
    fb.fill_rect(x, y0, BLOCK_W, y1 - y0, BLOCK)
    fb.fill_rect(x, y0, 4, y1 - y0, BLOCK_HI)
    fb.fill_rect(x + BLOCK_W - 4, y0, 4, y1 - y0, BLOCK_LO)


_tooth = array.array("h", (0, 0, 14, 0, 7, 9))


def draw_bounds(scroll, cam):
    """Rocky ceiling with spikes, grassy floor. Both scroll with the world."""
    ceil = int(CY + WORLD_TOP - cam)
    if ceil > -10:
        if ceil > 0:
            fb.fill_rect(0, 0, WIDTH, ceil, ROCK)
        off = -int(scroll) % 16
        for x in range(off - 16, WIDTH, 16):
            fb.poly(x, ceil, _tooth, ROCK, True)
        fb.hline(0, ceil, WIDTH, ROCK_HI)
    floor = int(CY + WORLD_BOTTOM - cam)
    if floor < HEIGHT:
        fb.fill_rect(0, floor, WIDTH, HEIGHT - floor, DIRT)
        off = -int(scroll) % 14
        for x in range(off - 14, WIDTH, 14):
            fb.line(x, floor + 8, x + 6, floor + 20, DIRT_LO)
        fb.fill_rect(0, floor, WIDTH, 6, GRASS)


flap = array.array("h", (0, 0, 0, 0, 0, 0))
beak = array.array("h", (0, -3, 7, 0, 0, 3))


def draw_bird(t, vy, dead=False):
    fb.ellipse(CX, CY, BIRD_R + 1, BIRD_R, BODY, True)
    # wing flaps faster while climbing
    phase = math.sin(t * (14 if vy < 0 else 8))
    wy = int(phase * 5)
    flap[0], flap[1] = -9, 0
    flap[2], flap[3] = -1, 0
    flap[4], flap[5] = -6, wy
    fb.poly(CX, CY + 1, flap, WING, True)
    fb.poly(CX + BIRD_R, CY + 1, beak, BEAK, True)
    fb.ellipse(CX + 4, CY - 3, 4, 4, WHITE, True)
    if dead:
        fb.line(CX + 2, CY - 5, CX + 6, CY - 1, BLACK)
        fb.line(CX + 6, CY - 5, CX + 2, CY - 1, BLACK)
    else:
        look = -1 if vy < -40 else (1 if vy > 40 else 0)
        fb.fill_rect(CX + 5, CY - 4 + look, 2, 2, BLACK)

# ---------------------------------------------------------------- game


BEST_FILE = "gap_glider_best.txt"


def load_best():
    try:
        with open(BEST_FILE) as f:
            return int(f.read())
    except (OSError, ValueError):
        pass
    try:
        with open("best.txt") as f:      # where the game kept it before it had a name
            return int(f.read())
    except (OSError, ValueError):
        return 0


def save_best(n):
    with open(BEST_FILE, "w") as f:
        f.write(str(n))


def hits(bx, by, r, x0, y0, x1, y1):
    """Circle vs rectangle."""
    nx = min(max(bx, x0), x1)
    ny = min(max(by, y0), y1)
    return (bx - nx) ** 2 + (by - ny) ** 2 < r * r


STEADY_DPS = 25.0     # summed gyro rate below which the board counts as held steady
LEVEL_FROM = 1.5      # s into the 3 s countdown from which the grip is averaged as level


def countdown(best, scroll, cam):
    """3-2-1 while averaging how the player holds the board over its last 1.5 s; returns that
    pitch as level, so the bird starts the round centred however the board is held.
    Also re-measures the gyro's zero offset, using only the moments the board is steady."""
    global gyro_bias
    pitch_sum, gsum, ng, n = 0.0, 0, 0, 0
    reset_pitch()
    ref = pitch
    t0 = time.ticks_ms()
    steady = True
    while True:
        el = time.ticks_diff(time.ticks_ms(), t0) / 1000
        if el >= 3:
            break
        gy, motion = sample()
        steady = motion < STEADY_DPS * GYRO_LSB_PER_DPS
        if el > LEVEL_FROM:   # level = how the board is held at the end of the countdown
            pitch_sum += wrap(pitch - ref)
            n += 1
            if steady:
                gsum += gy
                ng += 1
        draw_sky(scroll, cam)
        scroll += 20 * 0.03
        text("GAP GLIDER", CX, 52, BODY, 2)
        text("tilt to fly", CX, 74, DIM)
        draw_bird(el, math.sin(el * 3) * 50)
        text(str(3 - int(el)), CX, 140, TEXT, 4)
        text("hold steady" if steady else "hold still...", CX, 182, GRASS if steady else CAP)
        text("BEST %d" % best, CX, 198, DIM)
        progress_ring(el / 3, GRASS if steady else CAP)
        bezel()
        lcd.show(buf, sample, rows=40)
    if ng > 20:
        gyro_bias = gsum / ng
    return wrap(ref + pitch_sum / n) if n else pitch


def play(best):
    scroll = 0.0
    cam = 0.0
    level = countdown(best, scroll, cam)
    vy = 0.0
    score = 0
    gap_y = 0.0
    blocks = []                       # [screen x, gap centre (world y), gap height, passed]
    next_x = WIDTH + 30
    t_prev = time.ticks_us()
    t = 0.0
    reach = (WORLD_BOTTOM - WORLD_TOP) / 2
    speed = SPEED_START
    shown_level = 1
    banner_until = time.ticks_ms()
    while True:
        now = time.ticks_us()
        dt = min(time.ticks_diff(now, t_prev) / 1e6, 0.05)
        t_prev = now
        t += dt

        # tilt -> height. World y grows downward; the bird stays put and the camera moves.
        # MAX_TILT degrees from level reaches the ceiling or the ground (and a bit past, so
        # tipping too far still crashes).
        sample()
        tilt = wrap(pitch - level) * (-1 if INVERT else 1)
        target = max(-1.15, min(1.15, tilt / MAX_TILT)) * reach
        old = cam
        cam += (target - cam) * min(1.0, dt * FOLLOW)
        vy = (cam - old) / dt if dt else 0.0

        lv = level_of(score)
        if lv != shown_level:                       # level up: banner, then ease into the new speed
            shown_level = lv
            banner_until = time.ticks_add(time.ticks_ms(), 1500)
        speed += (SPEED_START + (lv - 1) * SPEED_STEP - speed) * min(1.0, dt * 1.5)
        dx = speed * dt
        scroll += dx
        next_x -= dx

        # spawn
        if next_x < WIDTH + BLOCK_W:
            gap = GAP_START - (level_of(score) - 1) * GAP_STEP
            gap_y = next_gap(gap_y, gap)
            blocks.append([next_x, gap_y, gap, False])
            next_x += SPACING

        # move, score, collide
        dead = cam - BIRD_R < WORLD_TOP + 6 or cam + BIRD_R > WORLD_BOTTOM   # spikes / ground
        for b in blocks:
            b[0] -= dx
            top = CY + (b[1] - cam) - b[2] / 2
            bottom = top + b[2]
            if not b[3] and b[0] + BLOCK_W < CX - BIRD_R:
                b[3] = True
                score += 1
            if (hits(CX, CY, BIRD_R, b[0], -1000, b[0] + BLOCK_W, top)
                    or hits(CX, CY, BIRD_R, b[0], bottom, b[0] + BLOCK_W, 1000)):
                dead = True
        if blocks and blocks[0][0] < -BLOCK_W - 4:
            blocks.pop(0)

        # draw
        draw_scene(scroll, cam, blocks)
        if dead:
            return score, (scroll, cam, blocks)
        draw_bird(t, vy)
        hud(score, cam, shown_level)
        if time.ticks_diff(banner_until, time.ticks_ms()) > 0:
            level_banner(shown_level, t)
        lcd.show(buf, sample, rows=40)


def next_gap(prev, gap):
    """Height of the next opening: MIN_SHIFT..DRIFT px up or down from the previous one,
    kept fully between ceiling and floor with room to spare. Near the ceiling or floor the
    move goes the other way, instead of piling up at the limit at the same height."""
    lo = WORLD_TOP + gap / 2 + 20
    hi = WORLD_BOTTOM - gap / 2 - 20
    d = random.uniform(MIN_SHIFT, DRIFT)
    up, down = prev - d, prev + d
    if up < lo:
        return min(hi, down)
    if down > hi:
        return max(lo, up)
    return up if random.random() < 0.5 else down


def level_of(score):
    return min(MAX_LEVEL, 1 + score // POINTS_PER_LEVEL)


def hud(score, cam, lv):
    s = str(score)
    pill(CX, 8, max(44, len(s) * 24 + 20), 32, PANEL)
    text(s, CX, 12, WHITE, 3)
    text("MAX" if lv == MAX_LEVEL else "LV %d" % lv, CX, 42, BODY if lv == MAX_LEVEL else DIM)
    altitude_gauge(cam)
    bezel()


def draw_scene(scroll, cam, blocks):
    """Everything except the bird and the score."""
    draw_sky(scroll, cam)
    for b in blocks:
        top = int(CY + (b[1] - cam) - b[2] / 2)
        draw_block(b[0], top, top + int(b[2]))
    draw_bounds(scroll, cam)

def level_banner(lv, t):
    """"LEVEL 2" (or "MAX LEVEL") under the bird, blinking, for a moment after a level up."""
    if int(t * 6) % 2:
        return
    msg = "MAX LEVEL" if lv == MAX_LEVEL else "LEVEL %d" % lv
    w = len(msg) * 16 + 20
    pill(CX, 164, w, 24, PANEL)
    text(msg, CX, 168, BODY, 2)

# ---------------------------------------------------------------- crash, game over, restart

SPARKS = (BODY, WING, BEAK, WHITE, RED)


def burst(n, speed):
    """Sparks flying out of the centre: [x, y, vx, vy, colour]."""
    out = []
    for i in range(n):
        a = random.random() * 2 * math.pi
        v = speed * (0.35 + random.random())
        out.append([float(CX), float(CY), v * math.cos(a), v * math.sin(a), SPARKS[i % len(SPARKS)]])
    return out


def draw_sparks(sparks, dt, size):
    for s in sparks:
        s[0] += s[2] * dt
        s[1] += s[3] * dt
        s[3] += 260 * dt          # sparks fall
        fb.fill_rect(int(s[0]), int(s[1]), size, size, s[4])


def explode(scene):
    """The bird bursts into sparks over the frozen scene."""
    sparks = burst(34, 170)
    t0 = time.ticks_ms()
    t_prev = t0
    while True:
        now = time.ticks_ms()
        el = time.ticks_diff(now, t0) / 1000
        if el > 1.0:
            return
        dt = time.ticks_diff(now, t_prev) / 1000
        t_prev = now
        draw_scene(*scene)
        if el < 0.12:                       # flash
            fb.ellipse(CX, CY, int(14 + el * 200), int(14 + el * 200), WHITE, True)
        r = int(10 + el * 140)
        fb.ellipse(CX, CY, r, r, CAP)        # shock ring
        draw_sparks(sparks, dt, 4 if el < 0.5 else 3)
        bezel()
        lcd.show(buf)


PANEL_R = 80


def game_over(score, best, new_best, scene):
    """A round score card in the middle of the frozen scene."""
    draw_scene(*scene)
    fb.ellipse(CX, CY, PANEL_R, PANEL_R, PANEL, True)
    for k in range(3):
        fb.ellipse(CX, CY, PANEL_R - k, PANEL_R - k, BODY if new_best else RED)
    text("GAME OVER", CX, CY - 58, RED)
    text(str(score), CX, CY - 44, WHITE, 5)
    if new_best:
        pill(CX, CY + 4, 96, 16, BODY)
        text("NEW BEST!", CX, CY + 8, PANEL)
    else:
        text("BEST %d" % best, CX, CY + 8, DIM)
    fb.hline(CX - 50, CY + 26, 100, EDGE)
    text("SHAKE HARD TO", CX, CY + 34, TEXT)
    text("PLAY AGAIN", CX, CY + 45, TEXT)
    bezel()
    lcd.show(buf)


def shake_hint(phase):
    """Wiggling arrows under the score card's text; redraws only those rows."""
    y = CY + 58
    fb.fill_rect(CX - 44, y, 88, 9, PANEL)
    d = 4 if phase else 0
    text("<<", CX - 26 - d, y, BODY)
    text(">>", CX + 26 + d, y, BODY)
    lcd.show(buf, y0=y, y1=y + 8)


# Shake to restart: the accelerometer minus its slow average (gravity) is the jolt. Measured on
# this board: holding still < 0.15 g, gentle shaking 0.8-2.8 g, hard shaking 3-6 g.
RESTART_JOLT = 1.1    # g: one shake stroke (a firm shake; handling the board stays under this)
RESTART_STROKES = 3   # strokes needed ...
RESTART_WINDOW = 1.6  # ... within this many seconds


def wait_for_shake():
    """Block until the board is shaken (a few strong strokes close together)."""
    grav = list(imu.read_raw()[:3])
    armed = False
    peak = 0.0
    strokes = []
    t0 = time.ticks_ms()
    t_hint = t0
    phase = 0
    idle = Idle()                         # dims, then power saving, while it lies still
    while True:
        time.sleep_ms(SLEEP_POLL_MS if idle.asleep else 4)
        r = imu.read_raw()
        d2 = 0
        for i in range(3):
            d = r[i] - grav[i]
            d2 += d * d
            grav[i] += 0.03 * d
        jolt = math.sqrt(d2) / ACC_LSB_PER_G
        now = time.ticks_ms()
        if idle.update(jolt):                 # woke from power saving: start the shake afresh
            t0, strokes, armed, peak = now, [], False, 0.0
            continue
        if idle.asleep:
            continue
        if time.ticks_diff(now, t_hint) > 220:
            t_hint = now
            phase ^= 1
            shake_hint(phase)
        if time.ticks_diff(now, t0) < 800:     # let the crash jolt and grip settle
            continue
        if armed and jolt > RESTART_JOLT:
            armed = False
            peak = jolt
            strokes.append(now)
            strokes = [t for t in strokes if time.ticks_diff(now, t) < RESTART_WINDOW * 1000]
            if len(strokes) >= RESTART_STROKES:
                lcd.brightness(BRIGHT)
                return
        elif not armed:
            peak = max(peak, jolt)
            if jolt < max(0.25, 0.4 * peak):
                armed = True


def boom(scene):
    """BOOM: white flash, a shockwave ring blasting outward, wobbling text and sparks."""
    sparks = burst(40, 260)
    t0 = time.ticks_ms()
    t_prev = t0
    while True:
        now = time.ticks_ms()
        el = time.ticks_diff(now, t0) / 1000
        if el > 1.1:
            return
        dt = time.ticks_diff(now, t_prev) / 1000
        t_prev = now
        if el < 0.08:
            fb.fill(WHITE)
        else:
            draw_scene(*scene)
            r = int(el * 220)
            for k in range(6):                  # thick shockwave
                fb.ellipse(CX, CY, r + k, r + k, CAP if k < 3 else RED)
            if r > 8:
                fb.ellipse(CX, CY, max(1, r - 40), max(1, r - 40), WHITE)
            draw_sparks(sparks, dt, 4)
            jx = random.randint(-4, 4) if el < 0.6 else 0
            jy = random.randint(-4, 4) if el < 0.6 else 0
            text("BOOM!", CX + jx + 3, CY - 18 + jy + 3, BLACK, 4)
            text("BOOM!", CX + jx, CY - 18 + jy, RED if int(el * 12) % 2 else CAP, 4)
        bezel()
        lcd.show(buf)


def main():
    """Play, crash (explosion), show the score, shake for a BOOM and the next round."""
    best = load_best()
    while True:
        score, scene = play(best)
        explode(scene)
        new_best = score > best
        if new_best:
            best = score
            save_best(best)
        game_over(score, best, new_best, scene)
        wait_for_shake()
        boom(scene)


if __name__ == "__main__":
    main()
