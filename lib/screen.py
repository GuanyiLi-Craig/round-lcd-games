# The display and the one frame buffer every game draws into.
# Import this before a game module (main.py does): the 240 x 240 RGB565 buffer needs one free
# 115 KB block, and compiling a big game first scatters its bytecode across the heap.
import gc
import framebuf
from gc9a01 import GC9A01, WIDTH, HEIGHT

lcd = GC9A01(brightness=0.8)
gc.collect()
buf = bytearray(WIDTH * HEIGHT * 2)
fb = framebuf.FrameBuffer(buf, WIDTH, HEIGHT, framebuf.RGB565)

# Scratch space for small images a game redraws while playing (e.g. big score digits: up to
# 4 digits of 24 x 24). Allocated here, before any game is compiled, for the same reason: later
# the heap is in small pieces and even a few KB can fail.
scratch = bytearray(4 * 24 * 24 * 2)
