"""Desktop stand-ins for the board: framebuf, machine, time, the display and the motion sensor.

install(pose) puts fake modules into sys.modules so a game's .py runs unchanged in CPython.
Time is virtual: it only moves when the game sleeps, reads the sensor or sends a frame, so a
simulated run is exact and repeatable however fast the computer is. Every frame the game sends
is recorded with its virtual time.
"""
import math
import importlib.util
import os
import sys
import types

import numpy as np

WIDTH = HEIGHT = 240

# MicroPython's built-in 8x8 font (characters 32..126, 8 column bytes each, bit 0 at the top),
# read from the board with framebuf.text.
_FONT = bytes.fromhex(
    "00000000000000000000004f4f0000000007070000070700147f7f14147f7f1400242e6b6b3a1200006333180c666300"
    "00327f4d4d777250000000040603010000001c3e63410000000041633e1c0000082a3e1c1c3e2a080008083e3e080800"
    "000080e0600000000008080808080800000000606000000000406030180c0602003e7f49457f3e000040447f7f404000"
    "00627351494f460000226349497f360000181814167f7f1000276745457d3900003e7f49497b3200000303797d070300"
    "00367f49497f360000266f49497f3e000000002424000000000080e46400000000081c36634141000014141414141400"
    "00414163361c080000020351590f0600003e7f414d4f2e00007c7e0b0b7e7c00007f7f49497f3600003e7f4141632200"
    "007f7f41633e1c00007f7f4949414100007f7f0909010100003e7f41497b3a00007f7f08087f7f000000417f7f410000"
    "002060417f3f0100007f7f1c36634100007f7f4040404000007f7f060c067f7f007f7f0e1c7f7f00003e7f41417f3e00"
    "007f7f09090f0600001e3f21617f5e00007f7f19396f460000266f49497b32000001017f7f010100003f7f40407f3f00"
    "001f3f60603f1f00007f7f3018307f7f0063771c1c77630000070f78780f0700006171594d47430000007f7f41410000"
    "0002060c18306040000041417f7f000000080c06060c0800c0c0c0c0c0c0c0c0000001030604000000207454547c7800"
    "007f7f44447c380000387c44446c280000387c44447f7f0000387c54545c580000087e7f090302000098bca4a4fc7c00"
    "007f7f04047c78000000007d7d0000000040c08080fd7d00007f7f30386c44000000417f7f400000007c7c1830187c7c"
    "007c7c04047c780000387c44447c380000fcfc24243c180000183c2424fcfc00007c7c04040c080000485c5454742000"
    "04043f7f44642000003c7c40407c3c00001c3c60603c1c00001c7c3018307c1c00446c38386c4400009cbca0a0fc7c00"
    "004464745c4c44000008083e77414100000000ffff000000004141773e0808000002030103020301")


# ---------------------------------------------------------------- virtual clock

class Clock:
    us = 0


clock = Clock()


def _make_time():
    t = types.ModuleType("time")
    t.ticks_us = lambda: clock.us
    t.ticks_ms = lambda: clock.us // 1000
    t.ticks_diff = lambda a, b: a - b
    t.ticks_add = lambda a, b: a + b

    def sleep_ms(ms):
        clock.us += int(ms * 1000)

    def sleep_us(us):
        clock.us += int(us)

    t.sleep_ms = sleep_ms
    t.sleep_us = sleep_us
    t.sleep = lambda s: sleep_us(s * 1e6)
    t.time = lambda: clock.us / 1e6
    return t

# ---------------------------------------------------------------- framebuf

RGB565, MONO_VLSB = 1, 0


class FrameBuffer:
    def __init__(self, buf, w, h, fmt):
        self.w, self.h, self.fmt, self.buf = w, h, fmt, buf
        if fmt == RGB565:
            self.a = np.frombuffer(buf, dtype="<u2", count=w * h).reshape(h, w)   # like framebuf, a bigger buffer is fine
        elif fmt != MONO_VLSB:
            raise ValueError("format not simulated")

    # -- pixels
    def _rect(self, x, y, w, h, c):
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.w, x + w), min(self.h, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        if self.fmt == RGB565:
            self.a[y0:y1, x0:x1] = c
        else:
            for yy in range(y0, y1):
                for xx in range(x0, x1):
                    i, bit = (yy >> 3) * self.w + xx, 1 << (yy & 7)
                    self.buf[i] = (self.buf[i] | bit) if c else (self.buf[i] & ~bit)

    def pixel(self, x, y, c=None):
        if c is None:
            return int(self.a[y, x]) if 0 <= x < self.w and 0 <= y < self.h else 0
        self._rect(x, y, 1, 1, c)

    def fill(self, c):
        self._rect(0, 0, self.w, self.h, c)

    def fill_rect(self, x, y, w, h, c):
        self._rect(int(x), int(y), int(w), int(h), c)

    def hline(self, x, y, w, c):
        self._rect(int(x), int(y), int(w), 1, c)

    def vline(self, x, y, h, c):
        self._rect(int(x), int(y), 1, int(h), c)

    def rect(self, x, y, w, h, c, f=False):
        if f:
            return self._rect(x, y, w, h, c)
        self._rect(x, y, w, 1, c)
        self._rect(x, y + h - 1, w, 1, c)
        self._rect(x, y, 1, h, c)
        self._rect(x + w - 1, y, 1, h, c)

    def line(self, x1, y1, x2, y2, c):
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        dx, dy = abs(x2 - x1), -abs(y2 - y1)
        sx, sy = (1 if x1 < x2 else -1), (1 if y1 < y2 else -1)
        err = dx + dy
        while True:
            self._rect(x1, y1, 1, 1, c)
            if x1 == x2 and y1 == y2:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x1 += sx
            if e2 <= dx:
                err += dx
                y1 += sy

    def ellipse(self, cx, cy, xr, yr, c, f=False, m=15):
        """m picks quadrants like MicroPython: bit 0 top-right, 1 top-left, 2 bottom-left, 3 bottom-right."""
        cx, cy, xr, yr = int(cx), int(cy), int(xr), int(yr)
        if xr <= 0 or yr <= 0:
            return self._rect(cx - xr, cy - yr, 2 * xr + 1, 2 * yr + 1, c)
        half = [int(round(xr * math.sqrt(max(0.0, 1 - (dy / (yr + 0.4)) ** 2)))) for dy in range(yr + 1)]

        def span(x0, x1, y):                           # x0..x1 on row y, clipped to the chosen quadrants
            top = y <= cy
            for lo, hi, bit in ((x0, cx, 2 if top else 4), (cx, x1, 1 if top else 8)):
                a, b = max(x0, lo), min(x1, hi)
                if m & bit and a <= b:
                    self._rect(a, y, b - a + 1, 1, c)

        if f:
            for dy in range(-yr, yr + 1):
                d = half[abs(dy)]
                span(cx - d, cx + d, cy + dy)
            return
        for dy in range(-yr, yr + 1):              # outline: join each row's edge to the next row's
            d = half[abs(dy)]
            nxt = half[min(yr, abs(dy) + 1)] if abs(dy) < yr else d
            w = max(1, d - nxt)
            span(cx - d, cx - d + w - 1, cy + dy)
            span(cx + d - w + 1, cx + d, cy + dy)

    def poly(self, x, y, coords, c, f=False):
        pts = [(x + coords[i], y + coords[i + 1]) for i in range(0, len(coords), 2)]
        if f:
            ys = [p[1] for p in pts]
            for yy in range(min(ys), max(ys) + 1):
                xs = []
                for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
                    if (ay <= yy < by) or (by <= yy < ay):
                        xs.append(ax + (yy - ay) * (bx - ax) / (by - ay))
                xs.sort()
                for a, b in zip(xs[0::2], xs[1::2]):
                    self._rect(int(math.ceil(a)), yy, int(math.floor(b)) - int(math.ceil(a)) + 1, 1, c)
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            self.line(ax, ay, bx, by, c)

    def blit(self, src, x, y, key=-1):
        x, y = int(x), int(y)
        for yy in range(src.h):
            for xx in range(src.w):
                v = int(src.a[yy, xx])
                if v != key:
                    self._rect(x + xx, y + yy, 1, 1, v)

    def text(self, s, x, y, c=1):
        x, y = int(x), int(y)
        for ch in s:
            o = ord(ch)
            if not 32 <= o <= 126:
                o = 127 if o == 127 else 32
            g = _FONT[(o - 32) * 8:(o - 31) * 8] if o <= 126 else bytes(8)
            for col, bits in enumerate(g):
                for row in range(8):
                    if bits >> row & 1:
                        self._rect(x + col, y + row, 1, 1, c)
            x += 8


def _make_framebuf():
    m = types.ModuleType("framebuf")
    m.FrameBuffer, m.RGB565, m.MONO_VLSB = FrameBuffer, RGB565, MONO_VLSB
    return m

# ---------------------------------------------------------------- display

FRAME_US = 30_000          # a full 240-row frame takes about 30 ms on the board


class Display:
    """What the glass shows (real RGB565), plus every frame sent, as (time_us, copy)."""

    def __init__(self):
        self.glass = np.zeros((HEIGHT, WIDTH), np.uint16)
        self.frames = []
        self.level = 1.0
        self.on_frame = None

    def send(self, buf, between, x0, y0, x1, y1, rows):
        src = np.frombuffer(buf, dtype="<u2").reshape(HEIGHT, WIDTH)
        swapped = ((src & 0xFF) << 8) | (src >> 8)       # rgb() stores colours byte-swapped
        n = y1 - y0 + 1
        for r0 in range(y0, y1 + 1, rows):
            r1 = min(y1 + 1, r0 + rows)
            self.glass[r0:r1, x0:x1 + 1] = swapped[r0:r1, x0:x1 + 1]
            clock.us += FRAME_US * (r1 - r0) // HEIGHT
            if between:
                between()
        self.frames.append((clock.us, self.glass.copy(), self.level))
        if self.on_frame:
            self.on_frame()


display = Display()


def _make_gc9a01():
    m = types.ModuleType("gc9a01")
    m.WIDTH = m.HEIGHT = WIDTH

    def rgb(r, g, b):
        c = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        return ((c & 0xFF) << 8) | (c >> 8)

    class GC9A01:
        def __init__(self, fast_spi=True, brightness=0.6):
            display.level = brightness

        def brightness(self, level):
            display.level = level

        def sleep(self):
            display.level = 0

        def wake(self):
            pass

        def show(self, buf, between=None, x0=0, y0=0, x1=WIDTH - 1, y1=HEIGHT - 1, rows=16):
            display.send(buf, between, x0, y0, x1, y1, rows)

    m.rgb, m.GC9A01 = rgb, GC9A01
    return m

# ---------------------------------------------------------------- motion sensor

ACC_LSB_PER_G = 8192
GYRO_LSB_PER_DPS = 32


class Pose:
    """How the simulated hand holds the board. `target` is where the hand is heading (degrees the
    top edge is raised); the board follows with a short lag, like a real wrist. `roll_target` is
    the same for turning the board in its own plane like a steering wheel (degrees, clockwise as
    the player sees the screen). `jolt` adds a shake (in g, along the screen-up axis)."""

    def __init__(self, pitch=35.0, lag=0.09):
        self.pitch = self.target = pitch
        self.lag = lag
        self.rate = 0.0
        self.roll = self.roll_target = 0.0
        self.roll_rate = 0.0
        self.jolt = 0.0
        self.t = 0
        self.wobble = 0.15          # degrees of hand tremor
        self.shake = (0, 0)         # (from_us, until_us): shake the board hard during this time


def _make_qmi8658(pose, rng):
    m = types.ModuleType("qmi8658")
    m.ACC_LSB_PER_G, m.GYRO_LSB_PER_DPS = ACC_LSB_PER_G, GYRO_LSB_PER_DPS

    class QMI8658:
        def __init__(self, i2c, addr=0x6B):
            pose.t = clock.us

        def read_raw(self):
            clock.us += 660                                   # one I2C read on the board
            dt = (clock.us - pose.t) / 1e6
            pose.t = clock.us
            if dt > 0:
                old = pose.pitch
                pose.pitch += (pose.target - pose.pitch) * min(1.0, dt / pose.lag)
                pose.pitch += rng.gauss(0, pose.wobble) * min(1.0, dt * 30)
                pose.rate = (pose.pitch - old) / dt
                old = pose.roll
                pose.roll += (pose.roll_target - pose.roll) * min(1.0, dt / pose.lag)
                pose.roll += rng.gauss(0, pose.wobble) * min(1.0, dt * 30)
                pose.roll_rate = (pose.roll - old) / dt
            p = math.radians(pose.pitch)
            q = math.radians(pose.roll)
            g = ACC_LSB_PER_G
            jolt = pose.jolt
            if pose.shake[0] <= clock.us < pose.shake[1]:
                jolt = 2.2 * math.sin(clock.us / 1e6 * 2 * math.pi * 4)   # 4 shakes a second
            # Gravity's push (up, 1 g) in board axes: screen-up -X, screen-right -Y, out -Z.
            ax = -g * math.sin(p) * math.cos(q) - jolt * g + rng.gauss(0, 20)
            ay = g * math.sin(p) * math.sin(q) + rng.gauss(0, 20)
            az = -g * math.cos(p) + rng.gauss(0, 20)
            gy = -pose.rate * GYRO_LSB_PER_DPS + rng.gauss(0, 3)
            gz = pose.roll_rate * GYRO_LSB_PER_DPS + rng.gauss(0, 3)    # clockwise turn reads +Z
            clip = lambda v: max(-32768, min(32767, int(v)))
            return (clip(ax), clip(ay), clip(az), clip(rng.gauss(0, 3)), clip(gy), clip(gz))

    m.QMI8658 = QMI8658
    return m


def _make_machine():
    m = types.ModuleType("machine")

    class Pin:
        IN = OUT = PULL_UP = PULL_DOWN = 0

        def __init__(self, *a, **k):
            pass

        def __call__(self, *a):
            return 0

        value = __call__

    class I2C:
        def __init__(self, *a, **k):
            pass

    m.Pin, m.I2C = Pin, I2C
    m.reset = lambda: None
    return m


def _make_micropython():
    """viper/native compile to machine code on the board; here they're plain Python. The
    pointer casts viper code uses (ptr16(buf)) become numpy views onto the same bytes."""
    import builtins
    m = types.ModuleType("micropython")
    m.viper = m.native = lambda f: f
    m.const = lambda v: v
    builtins.ptr16 = lambda b: np.frombuffer(b, dtype="<u2")
    builtins.ptr8 = lambda b: np.frombuffer(b, dtype=np.uint8)
    builtins.ptr32 = lambda b: np.frombuffer(b, dtype="<i4")   # viper reads 32-bit words as signed int
    return m


def install(pose, rng):
    """Replace the board modules. The game's `time` is the virtual clock."""
    sys.modules["micropython"] = _make_micropython()
    sys.modules["framebuf"] = _make_framebuf()
    sys.modules["machine"] = _make_machine()
    sys.modules["gc9a01"] = _make_gc9a01()
    sys.modules["qmi8658"] = _make_qmi8658(pose, rng)
    sys.modules["time"] = _make_time()
    spec = importlib.util.spec_from_file_location(        # the real lib/screen.py, on the fakes above
        "screen", os.path.join(os.path.dirname(__file__), "..", "..", "lib", "screen.py"))
    sys.modules["screen"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules["screen"])


def to_rgb(glass):
    """RGB565 array -> HxWx3 uint8."""
    r = ((glass >> 11) & 31).astype(np.uint16) * 255 // 31
    g = ((glass >> 5) & 63).astype(np.uint16) * 255 // 63
    b = (glass & 31).astype(np.uint16) * 255 // 31
    return np.dstack([r, g, b]).astype(np.uint8)
