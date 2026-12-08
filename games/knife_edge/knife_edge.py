"""Knife Edge: turn the board like a steering wheel to fly a plane through slots in walls.

You see the plane from behind as walls rush towards you out of the distance. Each wall has one
narrow slot at some angle; turn the board until the plane's wings line up with it. The slot's
outline turns green when the wings fit. Touching a wall is a crash.

Hold the board up facing you (not flat on a table): the turn is read from which way gravity
pulls across the screen, kept smooth by the gyro. The 3-2-1 countdown takes however you're
holding it as level. Every 10 walls is a new level: faster walls and tighter slots, and from
level 3 the slots spin as they come. Level 5 is the top. Shake the board to play again.
"""
import array
import math
import random
import time
import framebuf
import micropython
from machine import Pin, I2C
from gc9a01 import GC9A01, WIDTH, HEIGHT, rgb
from qmi8658 import QMI8658, GYRO_LSB_PER_DPS, ACC_LSB_PER_G

# Controls
INVERT = False        # True if the plane turns the opposite way to the board
ROLL_GAIN = 1.6       # plane angle per degree the board is turned (1.6: a 50 deg turn = 80 deg)
FOLLOW = 16.0         # 1/s: how quickly the plane catches up with the board

# World (z is distance ahead; 1 world unit at z = 1 is F pixels on screen)
F = 120.0
Z_PLANE = 1.0         # the plane flies this far ahead of the camera
Z_FAR = 9.0           # walls appear here
Z_GONE = 0.3          # and are dropped once this close to the camera
WALL_GAP = 3.4        # distance between walls
WALL_R = 1.3          # wall radius
SLOT_HL = 0.78        # slot half-length (the wings' half-span is SPAN)
SPAN = 0.5
THICK = 0.035         # wing half-thickness

# Levels: a new one every POINTS_PER_LEVEL walls, up to MAX_LEVEL; then only the score counts
POINTS_PER_LEVEL = 10
MAX_LEVEL = 5
SPEEDS = (2.6, 3.0, 3.4, 3.8, 4.2)      # walls' speed towards you, world units/s
FIT_DEG = (18, 16, 14, 12, 10)          # how far (deg) the wings may be off the slot's angle
SPINS = (0, 0, 18, 26, 34)              # deg/s slots spin while they approach
TURN_MIN, TURN_MAX = 30, 80             # each slot is turned this much from the one before
SLOT_RANGE = 80                         # slot angles stay within +-this (0 = level)

CX, CY = WIDTH // 2, HEIGHT // 2

SKY = rgb(10, 12, 30)
STAR = rgb(150, 165, 215)
WALL_COLORS = ((70, 200, 210), (215, 90, 190), (240, 160, 60))
FIT = rgb(80, 230, 110)
MISS = rgb(255, 120, 70)
PLANE = rgb(235, 238, 248)
PLANE_DARK = rgb(120, 130, 160)
FLAME = rgb(255, 170, 50)
TIP_L = rgb(255, 60, 60)
TIP_R = rgb(60, 255, 120)
WHITE = rgb(255, 255, 255)
BLACK = rgb(0, 0, 0)
TEXT = rgb(230, 235, 250)
DIM = rgb(140, 150, 185)
YELLOW = rgb(255, 205, 40)
RED = rgb(255, 60, 60)
PANEL = rgb(22, 26, 54)
EDGE = rgb(46, 56, 100)

lcd = GC9A01(brightness=0.8)
buf = bytearray(WIDTH * HEIGHT * 2)
fb = framebuf.FrameBuffer(buf, WIDTH, HEIGHT, framebuf.RGB565)
imu = QMI8658(I2C(1, scl=Pin(7), sda=Pin(6), freq=400_000))

# ---------------------------------------------------------------- input
# Screen-up is the sensor's -X, screen-right -Y, out of the screen -Z. With the board held up,
# gravity's push across the screen gives the turn: atan2(ay, -ax) is 0 when upright and grows
# as the board turns clockwise. The gyro's Z axis reads the same turn (clockwise = +Z) without
# noise but drifts, so the filter integrates the gyro and lets the accelerometer pull it back,
# less and less as the board lies flatter (flat, gravity says nothing about the turn).
# See .claude/skills/round-lcd-tilt-game/references/motion-filtering.md.
ACC_TRUST = 0.35      # seconds for the accelerometer to correct the gyro
G_TOLERANCE = 0.25    # accept the accelerometer while |a| is within ~25% of its resting value
UPRIGHT_MIN = 0.15    # share of gravity across the screen below which the board counts as flat
STEADY_DPS = 25.0
LEVEL_FROM = 1.5      # s into the 3 s countdown from which the grip is averaged as level


def wrap(deg):
    return (deg + 180) % 360 - 180


def wrap90(deg):
    """Slots look the same turned by 180 degrees, so compare angles in -90..90."""
    return (deg + 90) % 180 - 90


def _rest():
    n, gz_sum, g2_sum = 0, 0, 0
    for _ in range(60):
        r = imu.read_raw()
        gz_sum += r[5]
        g2_sum += r[0] * r[0] + r[1] * r[1] + r[2] * r[2]
        n += 1
        time.sleep_ms(5)
    return gz_sum / n, g2_sum / n


_r = imu.read_raw()
roll = math.degrees(math.atan2(_r[1], -_r[0]))
upright = 1.0             # share of gravity across the screen: 0 flat, 1 held straight up
gyro_bias, g2_rest = _rest()
_t_last = time.ticks_us()


def sample():
    """Read the sensor once and update `roll` and `upright`. Called often, also mid-frame."""
    global roll, upright, _t_last
    ax, ay, az, gx, gy, gz = imu.read_raw()
    now = time.ticks_us()
    dt = min(time.ticks_diff(now, _t_last) / 1e6, 0.05)
    _t_last = now
    roll += (gz - gyro_bias) / GYRO_LSB_PER_DPS * dt
    across = ax * ax + ay * ay
    total = across + az * az
    upright = across / total if total else 0.0
    if abs(total / g2_rest - 1) < 2 * G_TOLERANCE and upright > UPRIGHT_MIN:
        k = min(1.0, dt / ACC_TRUST) * min(1.0, upright * 2)
        roll += k * wrap(math.degrees(math.atan2(ay, -ax)) - roll)
    roll = wrap(roll)
    return gz, abs(gx) + abs(gy) + abs(gz)

def reset_roll():
    """Start the turn afresh from the accelerometer. The crash and the shake to restart can
    leave the filtered angle off, so every countdown starts from here."""
    global roll, _t_last
    sx = sy = 0
    for _ in range(8):
        r = imu.read_raw()
        sx += r[0]
        sy += r[1]
        time.sleep_ms(2)
    roll = math.degrees(math.atan2(sy, -sx))
    _t_last = time.ticks_us()

# ---------------------------------------------------------------- text and round-screen helpers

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


_RIM_SIN = [math.sin(math.radians(a)) for a in range(0, 360, 3)]
_RIM_COS = [math.cos(math.radians(a)) for a in range(0, 360, 3)]


def rim_dots(i0, i1, r, size, color):
    h = size // 2
    for i in range(i0, i1):
        fb.fill_rect(CX + int(r * _RIM_SIN[i]) - h, CY - int(r * _RIM_COS[i]) - h, size, size, color)


def progress_ring(frac, color):
    rim_dots(0, 120, 113, 3, EDGE)
    rim_dots(0, int(120 * max(0.0, min(1.0, frac))), 113, 5, color)


def bezel():
    fb.ellipse(CX, CY, 119, 119, EDGE)
    fb.ellipse(CX, CY, 118, 118, EDGE)


def pill(cx, y, w, h, color):
    r = h // 2
    fb.fill_rect(cx - w // 2 + r, y, w - 2 * r, h, color)
    fb.ellipse(cx - w // 2 + r, y + r, r, r, color, True)
    fb.ellipse(cx + w // 2 - r, y + r, r, r, color, True)


def shade(c, k):
    """Colour c (r, g, b) faded towards the sky by k (0 = full colour, 1 = sky)."""
    return rgb(int(c[0] + (10 - c[0]) * k), int(c[1] + (12 - c[1]) * k), int(c[2] + (30 - c[2]) * k))

# ---------------------------------------------------------------- scenery

stars = [[random.uniform(-1.4, 1.4), random.uniform(-1.4, 1.4), random.uniform(Z_GONE, Z_FAR)] for _ in range(24)]


def move_stars(dz):
    for s in stars:
        s[2] -= dz
        if s[2] < Z_GONE:
            s[0], s[1], s[2] = random.uniform(-1.4, 1.4), random.uniform(-1.4, 1.4), Z_FAR


def draw_stars():
    for x, y, z in stars:
        k = F / z
        sx, sy = CX + int(x * k), CY + int(y * k)
        if z < 3:                                  # close stars streak outwards
            k2 = F / (z + 0.25)
            fb.line(CX + int(x * k2), CY + int(y * k2), sx, sy, STAR)
        else:
            fb.pixel(sx, sy, STAR)


def slot_corners(z, ang, hw):
    s = F / z
    a = math.radians(ang)
    c, sn = math.cos(a), math.sin(a)
    hl, hwp = SLOT_HL * s, hw * s
    out = array.array("h", [0] * 8)
    for i, (u, v) in enumerate(((-hl, -hwp), (hl, -hwp), (hl, hwp), (-hl, hwp))):
        out[2 * i] = int(u * c - v * sn)
        out[2 * i + 1] = int(u * sn + v * c)
    return out


@micropython.viper
def _wall_rows(hline, cx: int, cy: int, r: int, col: int,
               a1l: int, a1h: int, b1: int, a2l: int, a2h: int, b2: int):
    """Fill the disc of radius r around (cx, cy) except the slot, with two hlines per row.
    The slot on row cy + d covers x - cx from max(a1l + b1*d, a2l + b2*d) to
    min(a1h + b1*d, a2h + b2*d), all in 1/256 pixel. Integers only: floats are slow here."""
    r2 = r * r
    dx = r
    dy = 0
    while dy <= r:
        while dx > 0 and dx * dx + dy * dy > r2:
            dx -= 1
        for k in range(2):
            d = dy if k == 0 else 0 - dy
            if k == 1 and dy == 0:
                break
            y = cy + d
            if y < 0 or y >= 240:
                continue
            xa = cx - dx
            xb = cx + dx
            if xa < 0:
                xa = 0
            if xb > 239:
                xb = 239
            lo = a1l + b1 * d
            hi = a1h + b1 * d
            lo2 = a2l + b2 * d
            hi2 = a2h + b2 * d
            if lo2 > lo:
                lo = lo2
            if hi2 < hi:
                hi = hi2
            if lo > hi:
                e1 = xb
                s2 = xb + 1
            else:
                e1 = cx + (0 - ((0 - lo) >> 8)) - 1      # left of the slot (ceil of lo)
                s2 = cx + (hi >> 8) + 1                  # right of the slot
                if e1 > xb:
                    e1 = xb
                if s2 < xa:
                    s2 = xa
            if e1 >= xa:
                hline(xa, y, e1 - xa + 1, col)          # framebuf fills the span in C
            if s2 <= xb:
                hline(s2, y, xb - s2 + 1, col)
        dy += 1


def draw_wall(w, lv, front):
    """A round wall with its slot cut out, so whatever is behind shows through the slot."""
    z, ang, color = w[0], w[1], w[4]
    s = F / z
    R = WALL_R * s
    if R < 2:
        return
    hw = slot_half_width(lv)
    hl, hwp = SLOT_HL * s, hw * s
    a = math.radians(ang)
    c, sn = math.cos(a), math.sin(a)
    if abs(c) < 0.002:                             # keep the divisions below finite
        c = 0.002 if c >= 0 else -0.002
    if abs(sn) < 0.002:
        sn = 0.002 if sn >= 0 else -0.002
    # Slot: |c*x + sn*d| <= hl and |-sn*x + c*d| <= hwp, solved for x on each row d.
    k = 256
    a1, b1 = hl / abs(c), -sn / c
    a2, b2 = hwp / abs(sn), c / sn
    fog = max(0.0, min(1.0, (z - 1.5) / (Z_FAR - 1.5)))
    _wall_rows(fb.hline, CX, CY, min(int(R), 400), shade(color, fog * 0.85),
               int(-a1 * k), int(a1 * k), int(b1 * k), int(-a2 * k), int(a2 * k), int(b2 * k))
    if R < 400:
        fb.ellipse(CX, CY, int(R), int(R), shade(color, fog * 0.85 + (1 - fog) * 0.4))
    if front is not None:                          # the next wall: slot outline says fit / no fit
        fb.poly(CX, CY, slot_corners(z, ang, hw), FIT if front else MISS)


_wing = array.array("h", [0] * 8)
_fin = array.array("h", [0] * 8)


def _rot(dst, pts, c, s):
    for i, (u, v) in enumerate(pts):
        dst[2 * i] = int(u * c - v * s)
        dst[2 * i + 1] = int(u * s + v * c)


def draw_plane(ang, t):
    """The plane from behind: wings, a tail fin, the engine glow."""
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    span = SPAN * F / Z_PLANE
    th = THICK * F / Z_PLANE
    _rot(_wing, ((-span, -th), (span, -th), (span, th), (-span, th)), c, s)
    fb.poly(CX, CY, _wing, PLANE, True)
    _rot(_fin, ((-2, 0), (2, 0), (1, -13), (-1, -13)), c, s)
    fb.poly(CX, CY, _fin, PLANE_DARK, True)
    fb.ellipse(CX, CY, 9, 9, PLANE, True)
    fb.ellipse(CX, CY, 5, 5, FLAME if int(t * 20) % 2 else YELLOW, True)
    fb.fill_rect(CX + int(-span * c) - 2, CY + int(-span * s) - 2, 4, 4, TIP_L)
    fb.fill_rect(CX + int(span * c) - 2, CY + int(span * s) - 2, 4, 4, TIP_R)

# ---------------------------------------------------------------- game rules


def level_of(score):
    return min(MAX_LEVEL, 1 + score // POINTS_PER_LEVEL)


def slot_half_width(lv):
    """Wide enough for wings off by up to FIT_DEG to pass."""
    return SPAN * math.sin(math.radians(FIT_DEG[lv - 1])) + THICK


def fits(plane_ang, slot_ang, lv):
    return abs(wrap90(plane_ang - slot_ang)) < FIT_DEG[lv - 1]


def next_slot(prev):
    """TURN_MIN..TURN_MAX degrees from the last slot, either way, staying within SLOT_RANGE."""
    d = random.uniform(TURN_MIN, TURN_MAX)
    a, b = prev + d, prev - d
    ok_a, ok_b = abs(a) <= SLOT_RANGE, abs(b) <= SLOT_RANGE
    if ok_a and ok_b:
        return a if random.random() < 0.5 else b
    if ok_a:
        return a
    if ok_b:
        return b
    return -prev * 0.5


BEST_FILE = "knife_edge_best.txt"


def load_best():
    try:
        with open(BEST_FILE) as f:
            return int(f.read())
    except (OSError, ValueError):
        return 0


def save_best(n):
    with open(BEST_FILE, "w") as f:
        f.write(str(n))

# ---------------------------------------------------------------- screens


def draw_scene(walls, plane_ang, t, lv, front=None):
    """Walls behind the plane far to near, the plane, then walls already past it (in front)."""
    fb.fill(SKY)
    draw_stars()
    nxt = _next_wall(walls)
    for w in reversed(walls):                      # the list runs near to far
        if w[0] > Z_PLANE:
            draw_wall(w, lv, front if w is nxt else None)
    if plane_ang is not None:
        draw_plane(plane_ang, t)
    for w in reversed(walls):
        if w[0] <= Z_PLANE:
            draw_wall(w, lv, None)


def _next_wall(walls):
    """The nearest wall still ahead of the plane."""
    for w in walls:
        if w[0] > Z_PLANE:
            return w
    return None


_bar = array.array("h", [0] * 8)


def guide(slot_ang, plane_ang, ok):
    """Marks on the rim at both ends of the next slot (so its angle is readable while the wall is
    still far away), and small white ticks where the wing tips point. Green when they line up."""
    color = FIT if ok else MISS
    for k in (0, 180):
        a = math.radians(slot_ang + k)
        c, s = math.cos(a), math.sin(a)
        _rot(_bar, ((96, -4), (113, -4), (113, 4), (96, 4)), c, s)
        fb.poly(CX, CY, _bar, color, True)
        a = math.radians(plane_ang + k)
        c, s = math.cos(a), math.sin(a)
        fb.line(CX + int(84 * c), CY + int(84 * s), CX + int(93 * c), CY + int(93 * s), WHITE)


def hud(score, lv):
    s = str(score)
    pill(CX, 8, max(44, len(s) * 24 + 20), 32, PANEL)
    text(s, CX, 12, WHITE, 3)
    text("MAX" if lv == MAX_LEVEL else "LV %d" % lv, CX, 42, YELLOW if lv == MAX_LEVEL else DIM)
    bezel()


def level_banner(lv, t):
    if int(t * 6) % 2:
        return
    msg = "MAX LEVEL" if lv == MAX_LEVEL else "LEVEL %d" % lv
    pill(CX, 176, len(msg) * 16 + 20, 24, PANEL)
    text(msg, CX, 180, YELLOW, 2)


def plane_target(level):
    """Where the plane should point for the way the board is held now (degrees, clockwise)."""
    a = wrap(roll - level) * ROLL_GAIN * (-1 if INVERT else 1)
    return max(-100.0, min(100.0, a))


def countdown(best):
    """3-2-1: starts the turn afresh, learns how the player holds the board over the last
    1.5 s (that turn becomes level, so the plane starts level) and re-measures
    the gyro's offset while the board is steady. The plane already follows the board."""
    global gyro_bias
    roll_sum, gsum, ng, n = 0.0, 0, 0, 0
    reset_roll()
    ref = roll
    ang = 0.0
    walls = []
    t0 = time.ticks_ms()
    t_prev = time.ticks_us()
    while True:
        now = time.ticks_us()
        dt = min(time.ticks_diff(now, t_prev) / 1e6, 0.05)
        t_prev = now
        el = time.ticks_diff(time.ticks_ms(), t0) / 1000
        if el >= 3:
            break
        gz, motion = sample()
        steady = motion < STEADY_DPS * GYRO_LSB_PER_DPS
        flat = upright < UPRIGHT_MIN
        if el > LEVEL_FROM:          # level = how the board is held at the end of the countdown
            roll_sum += wrap(roll - ref)
            n += 1
            if steady:
                gsum += gz
                ng += 1
        level = wrap(ref + roll_sum / n) if n else roll
        ang += (plane_target(level) - ang) * min(1.0, dt * FOLLOW)
        move_stars(1.2 * dt)
        draw_scene(walls, ang, el, 1)
        text("KNIFE EDGE", CX, 46, YELLOW, 2)
        text("turn to fly", CX, 68, DIM)
        text(str(3 - int(el)), CX, 150, TEXT, 4)
        if flat:
            hint, color = "hold it up", MISS
        elif not steady:
            hint, color = "hold still...", MISS
        else:
            hint, color = "like a wheel", FIT
        text(hint, CX, 190, color)
        text("BEST %d" % best, CX, 204, DIM)
        progress_ring(el / 3, FIT if steady and not flat else MISS)
        bezel()
        lcd.show(buf, sample, rows=60)
    if ng > 20:
        gyro_bias = gsum / ng
    return wrap(ref + roll_sum / n) if n else roll


def play(best):
    level = countdown(best)
    ang = 0.0
    score = 0
    lv = shown = 1
    speed = SPEEDS[0]
    walls = []                     # [z, slot angle, spin deg/s, scored, colour]
    slot = 0.0
    n_walls = 0
    banner_until = time.ticks_ms()
    t_prev = time.ticks_us()
    t = 0.0
    while True:
        now = time.ticks_us()
        dt = min(time.ticks_diff(now, t_prev) / 1e6, 0.05)
        t_prev = now
        t += dt

        sample()
        ang += (plane_target(level) - ang) * min(1.0, dt * FOLLOW)

        lv = level_of(score)
        if lv != shown:
            shown = lv
            banner_until = time.ticks_add(time.ticks_ms(), 1500)
        speed += (SPEEDS[lv - 1] - speed) * min(1.0, dt * 1.5)
        dz = speed * dt

        if not walls or walls[-1][0] < Z_FAR - WALL_GAP:
            slot = next_slot(slot)
            spin = SPINS[lv - 1] * (1 if random.random() < 0.5 else -1)
            walls.append([Z_FAR, slot, spin, False, WALL_COLORS[n_walls % len(WALL_COLORS)]])
            n_walls += 1

        dead = False
        for w in walls:
            before = w[0]
            w[0] -= dz
            w[1] += w[2] * dt
            if before > Z_PLANE >= w[0] and not w[3]:
                w[3] = True
                if fits(ang, w[1], lv):
                    score += 1
                else:
                    dead = True
        while walls and walls[0][0] < Z_GONE:
            walls.pop(0)
        move_stars(dz)

        nxt = _next_wall(walls)
        ok = nxt is not None and fits(ang, nxt[1], lv)
        draw_scene(walls, None if dead else ang, t, lv, ok)
        if dead:
            return score, (walls, ang, lv)
        if nxt is not None:
            guide(nxt[1], ang, ok)
        hud(score, lv)
        if time.ticks_diff(banner_until, time.ticks_ms()) > 0:
            level_banner(shown, t)
        lcd.show(buf, sample, rows=60)

# ---------------------------------------------------------------- crash, game over, restart

SPARKS = (PLANE, FLAME, YELLOW, WHITE, RED)


def burst(n, speed):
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
        s[3] += 260 * dt
        fb.fill_rect(int(s[0]), int(s[1]), size, size, s[4])


def frozen(scene):
    walls, ang, lv = scene
    draw_scene(walls, None, 0, lv)


def explode(scene):
    sparks = burst(36, 180)
    t0 = t_prev = time.ticks_ms()
    while True:
        now = time.ticks_ms()
        el = time.ticks_diff(now, t0) / 1000
        if el > 1.0:
            return
        dt = time.ticks_diff(now, t_prev) / 1000
        t_prev = now
        frozen(scene)
        if el < 0.12:
            fb.ellipse(CX, CY, int(16 + el * 220), int(16 + el * 220), WHITE, True)
        r = int(10 + el * 150)
        fb.ellipse(CX, CY, r, r, FLAME)
        draw_sparks(sparks, dt, 4 if el < 0.5 else 3)
        bezel()
        lcd.show(buf)


PANEL_R = 80


def game_over(score, best, new_best, scene):
    frozen(scene)
    fb.ellipse(CX, CY, PANEL_R, PANEL_R, PANEL, True)
    for k in range(3):
        fb.ellipse(CX, CY, PANEL_R - k, PANEL_R - k, YELLOW if new_best else RED)
    text("CRASHED", CX, CY - 58, RED)
    text(str(score), CX, CY - 44, WHITE, 5)
    if new_best:
        pill(CX, CY + 4, 96, 16, YELLOW)
        text("NEW BEST!", CX, CY + 8, PANEL)
    else:
        text("BEST %d" % best, CX, CY + 8, DIM)
    fb.hline(CX - 50, CY + 26, 100, EDGE)
    text("SHAKE TO", CX, CY + 34, TEXT)
    text("FLY AGAIN", CX, CY + 45, TEXT)
    bezel()
    lcd.show(buf)


def shake_hint(phase):
    y = CY + 58
    fb.fill_rect(CX - 44, y, 88, 9, PANEL)
    d = 4 if phase else 0
    text("<<", CX - 26 - d, y, YELLOW)
    text(">>", CX + 26 + d, y, YELLOW)
    lcd.show(buf, y0=y, y1=y + 8)


# Shake to restart (same detector as Gap Glider): the accelerometer minus its slow average.
RESTART_JOLT = 0.8
RESTART_STROKES = 3
RESTART_WINDOW = 1.5


def wait_for_shake():
    grav = list(imu.read_raw()[:3])
    armed = False
    peak = 0.0
    strokes = []
    t0 = t_hint = time.ticks_ms()
    phase = 0
    dimmed = False
    while True:
        time.sleep_ms(4)
        r = imu.read_raw()
        d2 = 0
        for i in range(3):
            d = r[i] - grav[i]
            d2 += d * d
            grav[i] += 0.03 * d
        jolt = math.sqrt(d2) / ACC_LSB_PER_G
        now = time.ticks_ms()
        if time.ticks_diff(now, t_hint) > 220:
            t_hint = now
            phase ^= 1
            shake_hint(phase)
        if time.ticks_diff(now, t0) < 800:
            continue
        if not dimmed and time.ticks_diff(now, t0) > 60_000:
            lcd.brightness(0.15)
            dimmed = True
        if armed and jolt > RESTART_JOLT:
            armed = False
            peak = jolt
            strokes.append(now)
            strokes = [t for t in strokes if time.ticks_diff(now, t) < RESTART_WINDOW * 1000]
            if len(strokes) >= RESTART_STROKES:
                lcd.brightness(0.8)
                return
        elif not armed:
            peak = max(peak, jolt)
            if jolt < max(0.25, 0.4 * peak):
                armed = True


def boom(scene):
    sparks = burst(40, 260)
    t0 = t_prev = time.ticks_ms()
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
            frozen(scene)
            r = int(el * 220)
            for k in range(6):
                fb.ellipse(CX, CY, r + k, r + k, FLAME if k < 3 else RED)
            draw_sparks(sparks, dt, 4)
            jx = random.randint(-4, 4) if el < 0.6 else 0
            jy = random.randint(-4, 4) if el < 0.6 else 0
            text("BOOM!", CX + jx + 3, CY - 18 + jy + 3, BLACK, 4)
            text("BOOM!", CX + jx, CY - 18 + jy, RED if int(el * 12) % 2 else FLAME, 4)
        bezel()
        lcd.show(buf)


def main():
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
