"""Gap Glider promo video, made from a simulated game (no camera, no board needed).

    uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/gap_glider_promo.py

Writes games/gap_glider/media/gap_glider_promo.mp4 (1920x1080, 30 fps) and a smaller
gap_glider_promo.gif for the README. The gameplay is the real gap_glider.py running in the
simulator (tools/sim), steered by an autopilot; the captions and device frame are drawn here.
Fonts are macOS's Avenir Next; elsewhere Pillow's default font is used.
"""
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from sim import board                                   # noqa: E402
from sim.gap_glider_play import LEVEL_ANGLE, play       # noqa: E402

W, H, FPS = 1920, 1080, 30
OUT = os.path.join(HERE, "..", "..", "games", "gap_glider", "media")
REPO = "github.com/GuanyiLi-Craig/round-lcd-games"

BG_IN, BG_OUT = (20, 27, 58), (5, 7, 18)
YELLOW = (255, 205, 40)
WHITE = (236, 240, 252)
MUTED = (150, 160, 195)
PURPLE = (185, 140, 245)

# ---------------------------------------------------------------- type

_AVENIR = "/System/Library/Fonts/Avenir Next.ttc"
_FACES = {"bold": 0, "demi": 2, "medium": 5, "regular": 7, "heavy": 8}


def font(size, face="regular"):
    try:
        return ImageFont.truetype(_AVENIR, size, index=_FACES[face])
    except OSError:
        return ImageFont.load_default(size)


def pixel_text(s, scale, color):
    """Text in the board's own 8x8 font, as an RGBA image."""
    img = Image.new("RGBA", (len(s) * 8 * scale, 8 * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ch in enumerate(s):
        o = ord(ch) if 32 <= ord(ch) <= 126 else 32
        for col, bits in enumerate(board._FONT[(o - 32) * 8:(o - 31) * 8]):
            for row in range(8):
                if bits >> row & 1:
                    x, y = (i * 8 + col) * scale, row * scale
                    d.rectangle((x, y, x + scale - 1, y + scale - 1), fill=color + (255,))
    return img


def wrap(text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if f.getlength(t) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]

# ---------------------------------------------------------------- backdrop and device


def make_background():
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W * 0.42) / W) ** 2 + ((yy - H * 0.45) / H) ** 2) / 0.75
    d = np.clip(d, 0, 1)[..., None]
    img = np.array(BG_IN) * (1 - d) + np.array(BG_OUT) * d
    return Image.fromarray(img.astype(np.uint8))


_rng = random.Random(3)
STARS = [(_rng.random() * W, _rng.random() * H, _rng.choice((1, 1, 2)), _rng.uniform(0.3, 1)) for _ in range(140)]


def draw_stars(img, t):
    d = ImageDraw.Draw(img)
    for x, y, r, b in STARS:
        sx = (x - t * 18 * r) % W
        tw = 0.6 + 0.4 * math.sin(t * 2 + x)
        c = tuple(int(v * b * tw) for v in (120, 135, 190))
        d.ellipse((sx - r, y - r, sx + r, y + r), fill=c)


SCREEN_R = 360                    # 240 px screen at 3x
DEV = 840                         # device layer size
DC = DEV // 2


def make_device():
    """Black round module with a metal rim, as an RGBA layer DEV x DEV (screen hole is drawn over)."""
    layer = Image.new("RGBA", (DEV, DEV), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for r, c in ((404, (92, 96, 112)), (398, (40, 42, 52)), (392, (20, 20, 26)), (370, (6, 6, 9))):
        d.ellipse((DC - r, DC - r, DC + r, DC + r), fill=c + (255,))
    return layer


def make_glass():
    """Soft reflection over the screen."""
    g = Image.new("L", (DEV, DEV), 0)
    ImageDraw.Draw(g).ellipse((DC - 330, DC - 380, DC + 200, DC - 40), fill=26)
    g = g.filter(ImageFilter.GaussianBlur(40))
    mask = Image.new("L", (DEV, DEV), 0)
    ImageDraw.Draw(mask).ellipse((DC - SCREEN_R, DC - SCREEN_R, DC + SCREEN_R, DC + SCREEN_R), fill=255)
    g = Image.fromarray((np.array(g, np.uint16) * np.array(mask, np.uint16) // 255).astype(np.uint8))
    layer = Image.new("RGBA", (DEV, DEV), (255, 255, 255, 0))
    layer.putalpha(g)
    return layer


def make_shadow():
    s = Image.new("L", (DEV + 200, DEV + 200), 0)
    ImageDraw.Draw(s).ellipse((100 + 20, 100 + 50, 100 + DEV - 20, 100 + DEV + 30), fill=170)
    return s.filter(ImageFilter.GaussianBlur(38))


SCREEN_MASK = Image.new("L", (2 * SCREEN_R, 2 * SCREEN_R), 0)
ImageDraw.Draw(SCREEN_MASK).ellipse((0, 0, 2 * SCREEN_R - 1, 2 * SCREEN_R - 1), fill=255)


def _persp_coeffs(src, dst):
    """Coefficients for Image.transform(PERSPECTIVE) mapping output quad dst -> input quad src."""
    a = []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    b = [c for p in src for c in p]
    return np.linalg.solve(np.array(a, float), np.array(b, float)).tolist()


def tilt_point(x, y, deg, f=2600.0):
    """Where a point (x, y from the layer's centre) lands when the layer is tipped by deg."""
    a = math.radians(deg)
    k = f / (f - y * math.sin(a))
    return x * k, y * math.cos(a) * k


def tilt_device(layer, deg):
    """Tip a square layer about its horizontal axis: top edge away from the viewer for positive deg."""
    if abs(deg) < 0.05:
        return layer
    n = layer.width
    c = n / 2
    quad = []
    for x, y in ((-c, -c), (c, -c), (c, c), (-c, c)):
        px, py = tilt_point(x, y, deg)
        quad.append((c + px, c + py))
    src = [(0, 0), (n, 0), (n, n), (0, n)]
    return layer.transform((n, n), Image.PERSPECTIVE, _persp_coeffs(src, quad), Image.BICUBIC)


DEVICE, GLASS, SHADOW = make_device(), make_glass(), make_shadow()

# ---------------------------------------------------------------- hands
# Two hands hold the module by its sides, thumbs on the rim, like a small steering wheel. They are
# drawn on a bigger square layer (HL) round the device, which then tips or turns as a whole; the
# forearms are drawn on the canvas from the moving wrists to elbows that stay put below the frame.
HL = 1300
HC = HL // 2
HAND_SCALE = 0.86                 # the held device is drawn at this size, leaving room for captions
SKIN, SKIN_DARK, NAIL = (226, 172, 138), (190, 134, 104), (244, 210, 192)
SLEEVE, CUFF = (46, 54, 92), (72, 82, 130)
WRISTS = ((-488, 250), (488, 250))   # wrist points on the HL layer, from its centre


def _capsule(d, p0, p1, w, fill):
    d.line([p0, p1], fill=fill, width=int(w))
    for x, y in (p0, p1):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill)


def make_hands():
    """(behind, in front): palms and wrists behind the module, thumbs over its rim."""
    back = Image.new("RGBA", (HL, HL), (0, 0, 0, 0))
    front = Image.new("RGBA", (HL, HL), (0, 0, 0, 0))
    db, df = ImageDraw.Draw(back), ImageDraw.Draw(front)
    for sd in (-1, 1):
        def P(x, y):
            return HC + sd * x, HC + y

        def box(x0, y0, x1, y1):
            (ax, ay), (bx, by) = P(x0, y0), P(x1, y1)
            return min(ax, bx), ay, max(ax, bx), by
        _capsule(db, P(482, 150), P(488, 250), 118, SKIN)                 # wrist
        db.ellipse(box(372, -118, 568, 214), fill=SKIN_DARK)              # palm, shaded outer edge
        db.ellipse(box(362, -122, 552, 206), fill=SKIN)
        for i, y in enumerate((-96, -40, 16)):                            # finger knuckles curling behind
            db.ellipse(box(520, y, 582, y + 58), fill=SKIN_DARK if i % 2 else SKIN)
        _capsule(df, P(446, 8), P(384, -84), 54, SKIN_DARK)                # thumb along the rim
        _capsule(df, P(442, 2), P(382, -90), 48, SKIN)
        df.ellipse(box(368, -104, 398, -76), fill=NAIL)
        df.ellipse(box(404, -14, 492, 78), fill=SKIN)                      # ball of the thumb
    return back, front


HANDS_BACK, HANDS_FRONT = make_hands()


def held(dev):
    """The device layer (DEV x DEV) in two hands, on an HL x HL layer."""
    layer = HANDS_BACK.copy()
    layer.alpha_composite(dev, (HC - DC, HC - DC))
    layer.alpha_composite(HANDS_FRONT)
    return layer


def place_held(canvas, layer, wrists, cx, cy, alpha=1.0):
    """Shadow, forearms (wrist to a fixed elbow), then the held device, centred on (cx, cy)."""
    k = HAND_SCALE
    sh = SHADOW.resize((int(SHADOW.width * k), int(SHADOW.height * k)))
    shl = Image.new("RGBA", sh.size, (0, 0, 0, 0))
    shl.putalpha(sh.point(lambda v: int(v * alpha)))
    canvas.alpha_composite(shl, (cx - sh.width // 2, cy - sh.height // 2 + 18))
    arms = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(arms)
    for (wx, wy), sd in zip(wrists, (-1, 1)):
        w = (cx + wx * k, cy + wy * k)
        e = (cx + sd * 470, cy + 780)
        _capsule(d, w, e, 150 * k, SLEEVE)
        _capsule(d, w, (w[0] + (e[0] - w[0]) * 0.14, w[1] + (e[1] - w[1]) * 0.14), 158 * k, CUFF)
    if alpha < 1:
        arms.putalpha(arms.getchannel("A").point(lambda v: int(v * alpha)))
    canvas.alpha_composite(arms)
    n = int(HL * k)
    layer = layer.resize((n, n), Image.BICUBIC)
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    canvas.alpha_composite(layer, (cx - n // 2, cy - n // 2))


TILT_GAIN = 2.6                   # the drawn device tips this many times the board's real tilt


def device_frame(fr):
    """The held device showing this frame, tipped as the hands tip the board; and its wrists."""
    layer = DEVICE.copy()
    rgb = fr["rgb"].astype(np.float32) * min(1.25, fr["bright"] / 0.8)
    screen = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((2 * SCREEN_R,) * 2, Image.NEAREST)
    layer.paste(screen, (DC - SCREEN_R, DC - SCREEN_R), SCREEN_MASK)
    layer.alpha_composite(GLASS)
    deg = (fr["pitch"] - LEVEL_ANGLE) * TILT_GAIN
    return tilt_device(held(layer), deg), [tilt_point(x, y, deg) for x, y in WRISTS]


DEVICE_POS = (680, 540)           # centre of the device on the canvas


LIFT = 9.0                        # px the hands raise the board per degree of tilt (the bird climbs)


def place_device(canvas, fr, t, alpha=1.0, offset=(0, 0)):
    cx, cy = DEVICE_POS[0] + offset[0], DEVICE_POS[1] + offset[1]
    cy -= int((fr["pitch"] - LEVEL_ANGLE) * LIFT)     # tip up and lift together, as a hand does
    if fr["shaking"]:
        cy += int(22 * math.sin(t * 2 * math.pi * 4))
        cx += int(6 * math.sin(t * 2 * math.pi * 8))
    layer, wrists = device_frame(fr)
    place_held(canvas, layer, wrists, cx, cy, alpha)

# ---------------------------------------------------------------- captions

CAP_X, CAP_W = 1230, 600


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def caption(canvas, cap, age, left):
    """Kicker, headline and body on the right; fades and slides in, fades out at the end."""
    kicker, head, body = cap
    a = ease(age / 0.45) * ease(left / 0.35)
    if a <= 0:
        return
    rise = int((1 - ease(age / 0.45)) * 34)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fk, fh, fb = font(26, "demi"), font(66, "bold"), font(32, "regular")
    hl, bl = wrap(head, fh, CAP_W), wrap(body, fb, CAP_W)
    block = 40 + 18 + len(hl) * 78 + 24 + len(bl) * 46
    y = H // 2 - block // 2 + rise
    d.rectangle((CAP_X, y + 6, CAP_X + 44, y + 10), fill=YELLOW)
    d.text((CAP_X + 60, y - 8), " ".join(kicker), font=fk, fill=YELLOW)
    y += 58
    for line in hl:
        d.text((CAP_X, y), line, font=fh, fill=WHITE)
        y += 78
    y += 24
    for line in bl:
        d.text((CAP_X, y), line, font=fb, fill=MUTED)
        y += 46
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    canvas.alpha_composite(layer)


def ff_badge(canvas, speed):
    d = ImageDraw.Draw(canvas)
    x, y = DEVICE_POS[0] + 250, DEVICE_POS[1] - 420
    d.rounded_rectangle((x, y, x + 150, y + 52), 26, fill=(30, 36, 70))
    for k in (0, 22):
        d.polygon([(x + 26 + k, y + 14), (x + 26 + k, y + 38), (x + 46 + k, y + 26)], fill=YELLOW)
    d.text((x + 80, y + 8), "%dx" % speed, font=font(30, "bold"), fill=WHITE)


def score_chip(canvas, fr):
    """Small live readout under the device: score and tilt."""
    d = ImageDraw.Draw(canvas)
    tilt = fr["pitch"] - LEVEL_ANGLE
    s = "TILT %+.0f°" % tilt
    f = font(24, "demi")
    w = f.getlength(s) + 40
    x, y = DEVICE_POS[0] - w / 2, DEVICE_POS[1] + 390
    d.rounded_rectangle((x, y, x + w, y + 42), 21, fill=(24, 30, 62))
    d.text((x + 20, y + 6), s, font=f, fill=MUTED)

# ---------------------------------------------------------------- title and end cards


def title_card(canvas, t, dur, end=False):
    a = ease(t / 0.6) * (1 if end else ease((dur - 0.45 - t) / 0.45))   # gone before the device arrives
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    title = pixel_text("GAP GLIDER", 14, YELLOW)
    y0 = 300 if not end else 270
    layer.alpha_composite(title, ((W - title.width) // 2, y0 + int((1 - ease(t / 0.6)) * 30)))
    d = ImageDraw.Draw(layer)

    def centred(text, f, y, color):
        d.text(((W - f.getlength(text)) / 2, y), text, font=f, fill=color)

    if not end:
        centred("A tilt-to-fly game for a 1.28-inch round screen", font(46, "medium"), y0 + 170, WHITE)
        centred("Raspberry Pi RP2040  ·  MicroPython  ·  open source", font(30, "regular"), y0 + 240, MUTED)
        bird_y = y0 + 380 + int(10 * math.sin(t * 4))
        _bird(d, W // 2, bird_y, t)
    else:
        centred("Tilt. Fly. Shake. Repeat.", font(52, "bold"), y0 + 170, WHITE)
        centred("Open-source MicroPython games for the Waveshare RP2040 round LCD", font(32, "regular"), y0 + 250, MUTED)
        f = font(40, "demi")
        url_w = f.getlength(REPO) + 70
        x = (W - url_w) / 2
        d.rounded_rectangle((x, y0 + 340, x + url_w, y0 + 410), 35, fill=(30, 36, 70))
        d.text((x + 35, y0 + 351), REPO, font=f, fill=YELLOW)
        centred("Also on the board: Knife Edge.", font(30, "regular"), y0 + 450, MUTED)
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    canvas.alpha_composite(layer)


def _bird(d, x, y, t):
    s = 4
    d.ellipse((x - 10 * s, y - 9 * s, x + 10 * s, y + 9 * s), fill=(255, 205, 40))
    wy = int(math.sin(t * 10) * 5 * s)
    d.polygon([(x - 9 * s, y + s), (x - s, y + s), (x - 6 * s, y + s + wy)], fill=(235, 150, 20))
    d.polygon([(x + 9 * s, y - 2 * s), (x + 16 * s, y + s), (x + 9 * s, y + 4 * s)], fill=(255, 110, 50))
    d.ellipse((x, y - 7 * s, x + 8 * s, y + s), fill=(255, 255, 255))
    d.rectangle((x + 5 * s, y - 4 * s, x + 7 * s, y - 2 * s), fill=(0, 0, 0))

# ---------------------------------------------------------------- the cut


def build_cut(frames):
    """Segments of the simulated game: (sim start, sim end, speed, caption)."""
    def first(cond):
        return next(f["t"] for f in frames if cond(f))

    t_cd = first(lambda f: f["phase"] == "countdown")
    t_play = first(lambda f: f["phase"] == "play")
    t_lv2 = first(lambda f: f["phase"] == "play" and f["level"] == 2)
    t_boom_out = first(lambda f: f["phase"] == "explode")
    t_wait = first(lambda f: f["phase"] == "wait_for_shake")
    t_end = frames[-1]["t"]
    cut = [
        (t_cd, t_play, 1, ("CALIBRATES ITSELF", "Hold it however you like.",
                           "The 3-2-1 countdown learns your grip as level, and waits until you hold still.")),
        (t_play, t_play + 7, 1, ("TILT TO FLY", "Your hand is the joystick.",
                                 "Tip the top edge up to climb, down to dive. The bird follows the angle, one to one.")),
        (t_play + 7, t_lv2 - 1.6, 4, ("ALWAYS MOVING", "No two gaps alike.",
                                      "Every opening shifts up or down from the last, so you're always steering.")),
        (t_lv2 - 1.6, t_lv2 + 3.0, 1, ("LEVEL UP", "Faster every 15 points.",
                                       "Five levels of speed and tighter gaps. After that, it's just you and the score.")),
        (t_lv2 + 3.0, t_boom_out - 1.4, 4, ("ENDLESS", "Chase your best.",
                                            "Your high score is saved on the board, ready for the next round.")),
        (t_boom_out - 1.4, t_wait + 1.2, 1, ("ONE TOUCH", "...and it's over.",
                                             "Clip a block, the spikes or the ground and the bird bursts.")),
        (t_wait + 1.2, t_end, 1, ("SHAKE TO RESTART", "No buttons. No touch.",
                                  "Give it a few firm shakes for a BOOM and the next round.")),
    ]
    for (_, a1, _, _), (b0, _, _, _) in zip(cut, cut[1:]):
        assert a1 <= b0 + 1e-6, "segments overlap: crash later (crash_at) or shorten the cut"
    return cut


def main():
    frames = play(crash_at=24)
    times = np.array([f["t"] for f in frames])
    cut = build_cut(frames)
    bg = make_background()
    os.makedirs(OUT, exist_ok=True)
    mp4 = os.path.join(OUT, "gap_glider_promo.mp4")

    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    enc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "slow", "-movflags", "+faststart", mp4],
                           stdin=subprocess.PIPE)

    def emit(img):
        enc.stdin.write(img.convert("RGB").tobytes())

    def frame_at(st):
        return frames[max(0, int(np.searchsorted(times, st, side="right")) - 1)]

    TITLE, END = 3.4, 4.5
    n_title = int(TITLE * FPS)
    clock = 0.0
    first_fr = frame_at(cut[0][0])
    for i in range(n_title):                                 # title, then the device slides in
        t = i / FPS
        c = bg.copy().convert("RGBA")
        draw_stars(c, clock)
        title_card(c, t, TITLE)
        if t > TITLE - 0.4:
            k = ease((t - (TITLE - 0.4)) / 0.4)
            place_device(c, first_fr, clock, alpha=k, offset=(0, int((1 - k) * 60)))
        emit(c)
        clock += 1 / FPS

    for seg_i, (s0, s1, speed, cap) in enumerate(cut):
        dur = (s1 - s0) / speed
        n = max(1, int(round(dur * FPS)))
        for i in range(n):
            age = i / FPS
            st = s0 + age * speed
            fr = frame_at(st)
            c = bg.copy().convert("RGBA")
            draw_stars(c, clock)
            place_device(c, fr, clock)
            score_chip(c, fr)
            if speed > 1:
                ff_badge(c, speed)
            # captions: the two fast segments keep the caption of the one before them showing
            caption(c, cap, age if seg_i == 0 or cut[seg_i - 1][3] != cap else age + 1, dur - age)
            emit(c)
            clock += 1 / FPS

    last = frame_at(times[-1])
    for i in range(int(END * FPS)):                          # end card over the fading device
        t = i / FPS
        c = bg.copy().convert("RGBA")
        draw_stars(c, clock)
        k = 1 - ease(t / 0.6)
        if k > 0:
            place_device(c, last, clock, alpha=k)
        title_card(c, t, END, end=True)
        emit(c)
        clock += 1 / FPS

    enc.stdin.close()
    enc.wait()
    print("saved", mp4, "%.1f s" % clock)

    gif = os.path.join(OUT, "gap_glider_promo.gif")
    vf = "fps=12,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", mp4, "-vf", vf, gif], check=True)
    print("saved", gif, "%.1f MB" % (os.path.getsize(gif) / 1e6))


if __name__ == "__main__":
    main()
