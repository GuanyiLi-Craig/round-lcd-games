# The display and the one frame buffer every game draws into.
# Import this before a game module (main.py does): the 240 x 240 RGB565 buffer needs one free
# 115 KB block, and compiling a big game first scatters its bytecode across the heap.
import gc
import time
import framebuf
from gc9a01 import GC9A01, WIDTH, HEIGHT

lcd = GC9A01(brightness=0.8)          # BRIGHT below
gc.collect()
buf = bytearray(WIDTH * HEIGHT * 2)
fb = framebuf.FrameBuffer(buf, WIDTH, HEIGHT, framebuf.RGB565)

# Scratch space for small images a game redraws while playing (e.g. big score digits: up to
# 4 digits of 24 x 24). Allocated here, before any game is compiled, for the same reason: later
# the heap is in small pieces and even a few KB can fail.
scratch = bytearray(4 * 24 * 24 * 2)


# Power saving while a game waits (the game-over screen). Still for DIM_AFTER_MS: the backlight
# dims. Still for SLEEP_AFTER_MS: power-saving mode, with the backlight off and the panel asleep;
# the game should then check the sensor only every SLEEP_POLL_MS. Any movement brings it back.
BRIGHT = 0.8
DIM_LEVEL = 0.12
DIM_AFTER_MS = 20_000
SLEEP_AFTER_MS = 60_000
SLEEP_POLL_MS = 100
STILL_G = 0.08          # movement (g, gravity removed) below this counts as lying still


class Idle:
    def __init__(self):
        self.t_move = time.ticks_ms()
        self.state = 0      # 0 on, 1 dimmed, 2 power saving

    @property
    def asleep(self):
        return self.state == 2

    def update(self, jolt):
        """Call with each movement reading (g). True means the screen has just woken from power
        saving: the movement that woke it shouldn't count as anything else."""
        now = time.ticks_ms()
        if jolt > STILL_G:
            self.t_move = now
            woke = self.state == 2
            if woke:
                lcd.wake()
                lcd.show(buf)
            if self.state:
                lcd.brightness(BRIGHT)
                self.state = 0
            return woke
        still = time.ticks_diff(now, self.t_move)
        if self.state == 0 and still > DIM_AFTER_MS:
            lcd.brightness(DIM_LEVEL)
            self.state = 1
        elif self.state == 1 and still > SLEEP_AFTER_MS:
            lcd.sleep()
            self.state = 2
        return False
