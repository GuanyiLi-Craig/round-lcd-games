"""Board check, runs on the board after the drivers are copied over:

    python3 tools/pyb.py run tools/check_board.py 30

Draws a test screen (coloured rings and "HELLO"), checks the motion sensor and measures its
resting offsets, lists the games on the board and which one main.py starts. Ends with a line
"RESULT: OK" or "RESULT: FAIL <what>".
"""
import gc
import math
import os
import sys
import time

problems = []
print("firmware:", sys.implementation.name, ".".join(str(v) for v in sys.implementation.version[:3]),
      "|", getattr(sys.implementation, "_machine", "?"))

try:
    import framebuf
    from gc9a01 import GC9A01, WIDTH, HEIGHT, rgb
    lcd = GC9A01(brightness=0.8)
    buf = bytearray(WIDTH * HEIGHT * 2)
    fb = framebuf.FrameBuffer(buf, WIDTH, HEIGHT, framebuf.RGB565)
    fb.fill(rgb(10, 12, 30))
    for i, c in enumerate(((255, 60, 60), (255, 205, 40), (80, 230, 110), (70, 200, 210), (185, 140, 245))):
        r = 118 - i * 12
        for k in range(8):
            fb.ellipse(120, 120, r - k, r - k, rgb(*c))
    fb.ellipse(120, 120, 58, 58, rgb(10, 12, 30), True)
    s = "HELLO"                               # at 4x, centred
    w = len(s) * 8
    b = bytearray(w)
    framebuf.FrameBuffer(b, w, 8, framebuf.MONO_VLSB).text(s, 0, 0, 1)
    for x in range(w):
        for y in range(8):
            if (b[x] >> y) & 1:
                fb.fill_rect(120 - w * 2 + x * 4, 104 + y * 4, 4, 4, rgb(255, 255, 255))
    fb.text("setup ok", 120 - 32, 142, rgb(150, 160, 195))
    lcd.show(buf)
    print("display: sent a test screen (rings in red, yellow, green, teal, purple and HELLO)")
    del buf, fb
    gc.collect()
except Exception as e:
    problems.append("display")
    print("display: FAIL", repr(e))

try:
    from machine import I2C, Pin
    from qmi8658 import QMI8658, ACC_LSB_PER_G, GYRO_LSB_PER_DPS
    imu = QMI8658(I2C(1, scl=Pin(7), sda=Pin(6), freq=400_000))
    n = 200
    acc = [0.0, 0.0, 0.0]
    gyr = [0.0, 0.0, 0.0]
    mags = []
    for _ in range(n):
        r = imu.read_raw()
        for i in range(3):
            acc[i] += r[i]
            gyr[i] += r[3 + i]
        mags.append(math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]) / ACC_LSB_PER_G)
        time.sleep_ms(3)
    g = sum(mags) / n
    sd = math.sqrt(sum((m - g) ** 2 for m in mags) / n)
    offs = [v / n / GYRO_LSB_PER_DPS for v in gyr]
    print("motion sensor: found at 0x%02X" % imu.addr)
    print("  gravity %.3f g (noise %.3f g); gyro offset x %.1f y %.1f z %.1f deg/s" % (g, sd, offs[0], offs[1], offs[2]))
    if not 0.8 < g < 1.3:
        problems.append("accelerometer")
        print("  accelerometer reads far from 1 g: FAIL")
    if sd > 0.1:
        print("  (the board was moving; lay it flat and still for a cleaner reading)")
    if max(abs(o) for o in offs) > 15 and sd < 0.05:
        problems.append("gyro")
        print("  gyro offset over 15 deg/s while still: FAIL")
except Exception as e:
    problems.append("motion sensor")
    print("motion sensor: FAIL", repr(e))

skip = ("main.py", "boot.py", "gc9a01.py", "qmi8658.py", "screen.py")
games = sorted(f[:-3] for f in os.listdir() if f.endswith(".py") and f not in skip and not f.endswith("_scene.py"))
print("games on the board:", ", ".join(games) or "none")
try:
    main = open("main.py").read()
    print("main.py starts:", [ln for ln in main.split("\n") if ln.startswith("GAME")] or main.strip()[:60])
except OSError:
    print("main.py: missing (nothing starts at power-up)")
print("free memory: %d bytes" % gc.mem_free())
print("RESULT:", "OK" if not problems else "FAIL " + ", ".join(problems))
