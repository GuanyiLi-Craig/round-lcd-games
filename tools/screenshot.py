"""Draw a frame on the board and save what is in its frame buffer as a PNG (no camera needed).

uv run --no-project --with pillow python tools/screenshot.py GAME "DRAW CODE" out.png

GAME is the module on the board (e.g. gap_glider); it must draw into screen.buf (`from screen import buf`) and
not start playing on import (start it from main() only). DRAW CODE runs with everything from the
game imported, e.g.:

  tools/screenshot.py gap_glider "draw_scene(0, 0, []); draw_bird(0, 0); hud(7, 0, 1)" hud.png

The PNG is 2x size with the corners outside the round glass blanked to white.
"""
import base64
import os
import subprocess
import sys

from PIL import Image, ImageDraw

game, code, out = sys.argv[1:4]
script = f"""
import ubinascii
import screen          # the frame buffer first, as main.py does
from {game} import *
{code}
import gc
mv = memoryview(buf)                   # small chunks, no copies: the heap is tight once a game is loaded
for i in range(0, len(buf), 1200):
    gc.collect()
    print(ubinascii.b2a_base64(mv[i:i+1200]).decode().strip())
print("END")
"""
tmp = out + ".py"
open(tmp, "w").write(script)
try:
    pyb = os.path.join(os.path.dirname(__file__), "pyb.py")
    text = subprocess.run([sys.executable, pyb, "run", tmp, "60"], capture_output=True, text=True, check=True).stdout
finally:
    os.remove(tmp)
lines = text.split("END")[0].split()
raw = b"".join(base64.b64decode(l) for l in lines)
if len(raw) != 240 * 240 * 2:
    raise SystemExit("got %d bytes, not a 240x240 frame:\n%s" % (len(raw), text[-2000:]))
img = Image.new("RGB", (240, 240))
img.putdata([(((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31)
             for v in ((raw[i] << 8) | raw[i + 1] for i in range(0, len(raw), 2))])  # byte-swapped RGB565
mask = Image.new("L", (240, 240), 0)
ImageDraw.Draw(mask).ellipse((0, 0, 239, 239), fill=255)
bg = Image.new("RGB", (240, 240), (255, 255, 255))
bg.paste(img, (0, 0), mask)
bg.resize((480, 480), Image.NEAREST).save(out)
print("saved", out)
