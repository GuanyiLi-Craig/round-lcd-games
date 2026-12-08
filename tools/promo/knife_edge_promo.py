"""Knife Edge promo video, made from a simulated game (no camera, no board needed).

    uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/knife_edge_promo.py

Writes games/knife_edge/media/knife_edge_promo.mp4 (1920x1080, 30 fps) and a smaller
knife_edge_promo.gif for the README. The gameplay is the real knife_edge.py running in the
simulator (tools/sim), steered by an autopilot; the device on screen turns as the simulated hand
turns the board. Backdrop, device and captions come from gap_glider_promo.py.
"""
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gap_glider_promo as gp                            # noqa: E402  (also puts tools/ on the path)
from sim.knife_edge_play import play                     # noqa: E402

W, H, FPS = gp.W, gp.H, gp.FPS
OUT = os.path.join(HERE, "..", "..", "games", "knife_edge", "media")
ease, font = gp.ease, gp.font
ORANGE = (255, 150, 40)
CYAN = (110, 210, 255)


def device_frame(fr):
    """The held device showing this frame, turned as the hands turn the board; and its wrists."""
    layer = gp.DEVICE.copy()
    rgb = fr["rgb"].astype(np.float32) * min(1.25, fr["bright"] / 0.8)
    screen = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((2 * gp.SCREEN_R,) * 2, Image.NEAREST)
    layer.paste(screen, (gp.DC - gp.SCREEN_R, gp.DC - gp.SCREEN_R), gp.SCREEN_MASK)
    r = fr["roll"]
    layer = gp.held(layer).rotate(-r, Image.BICUBIC)     # clockwise turn of the board = clockwise on screen
    layer.alpha_composite(gp.GLASS, (gp.HC - gp.DC, gp.HC - gp.DC))   # the room's reflection stays put
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
    return layer, [(x * c - y * s, x * s + y * c) for x, y in gp.WRISTS]


def place_device(canvas, fr, t, alpha=1.0, offset=(0, 0)):
    cx, cy = gp.DEVICE_POS[0] + offset[0], gp.DEVICE_POS[1] + offset[1]
    if fr["shaking"]:
        cy += int(22 * math.sin(t * 2 * math.pi * 4))
        cx += int(6 * math.sin(t * 2 * math.pi * 8))
    layer, wrists = device_frame(fr)
    gp.place_held(canvas, layer, wrists, cx, cy, alpha)


def turn_chip(canvas, fr):
    """Small live readout under the device: how far the board is turned, and the score."""
    d = ImageDraw.Draw(canvas)
    s = "TURN %+.0f°   ·   SCORE %d" % (fr["roll"], fr["score"])
    f = font(24, "demi")
    w = f.getlength(s) + 40
    x, y = gp.DEVICE_POS[0] - w / 2, gp.DEVICE_POS[1] + 390
    d.rounded_rectangle((x, y, x + w, y + 42), 21, fill=(24, 30, 62))
    d.text((x + 20, y + 6), s, font=f, fill=gp.MUTED)


def _jet(d, x, y, ang, s=5):
    """The jet from behind, as on the board, turned by ang degrees."""
    c, sn = math.cos(math.radians(ang)), math.sin(math.radians(ang))

    def pts(p):
        return [(x + (u * c - v * sn) * s, y + (u * sn + v * c) * s) for u, v in p]
    d.polygon(pts([(-30, -1), (-11, -4), (11, -4), (30, -1), (30, 2), (11, 5), (-11, 5), (-30, 2)]), fill=(196, 202, 216))
    for side in (-1, 1):
        d.polygon(pts([(4 * side, -6), (8 * side, -6), (13 * side, -15), (10 * side, -16)]), fill=(112, 120, 140))
    d.polygon(pts([(-12, 0), (-9, -7), (0, -10), (9, -7), (12, 0), (9, 7), (0, 9), (-9, 7)]), fill=(196, 202, 216))
    for (u, v), col, r in (((0, -7), (40, 90, 150), 3), ((-5, 4), (140, 210, 255), 3), ((5, 4), (140, 210, 255), 3)):
        (px, py), = pts([(u, v)])
        d.ellipse((px - r * s, py - r * s, px + r * s, py + r * s), fill=col)
    for (u, v), col in (((-30, 0), (255, 60, 60)), ((30, 0), (60, 255, 120))):
        (px, py), = pts([(u, v)])
        d.rectangle((px - 2 * s, py - 2 * s, px + 2 * s, py + 2 * s), fill=col)


def _door(d, x, y, r, slot_ang, t):
    """A blast door with its slot, for the title card."""
    d.ellipse((x - r, y - r, x + r, y + r), fill=(78, 86, 106))
    d.arc((x - r, y - r, x + r, y + r), 120, 300, fill=(150, 158, 178), width=4)
    for i in range(0, 24, 2):
        a0, a1 = math.radians(i * 15), math.radians(i * 15 + 15)
        a2 = math.radians(i * 15 + 30)
        d.polygon([(x + 0.82 * r * math.cos(a0), y + 0.82 * r * math.sin(a0)),
                   (x + 0.82 * r * math.cos(a1), y + 0.82 * r * math.sin(a1)),
                   (x + 0.92 * r * math.cos(a2), y + 0.92 * r * math.sin(a2)),
                   (x + 0.92 * r * math.cos(a1), y + 0.92 * r * math.sin(a1))], fill=ORANGE)
    c, sn = math.cos(math.radians(slot_ang)), math.sin(math.radians(slot_ang))
    hl, hw = 0.6 * r, 0.09 * r
    d.polygon([(x + u * c - v * sn, y + u * sn + v * c) for u, v in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw))],
              fill=(10, 12, 22), outline=(80, 230, 110), width=3)


def title_card(canvas, t, dur, end=False):
    a = ease(t / 0.6) * (1 if end else ease((dur - 0.45 - t) / 0.45))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    title = gp.pixel_text("KNIFE EDGE", 14, gp.YELLOW)
    y0 = 300 if not end else 270
    layer.alpha_composite(title, ((W - title.width) // 2, y0 + int((1 - ease(t / 0.6)) * 30)))
    d = ImageDraw.Draw(layer)

    def centred(text, f, y, color):
        d.text(((W - f.getlength(text)) / 2, y), text, font=f, fill=color)

    if not end:
        centred("Steer a jet through blast doors on a 1.28-inch round screen", font(46, "medium"), y0 + 170, gp.WHITE)
        centred("Raspberry Pi RP2040  ·  MicroPython  ·  open source", font(30, "regular"), y0 + 240, gp.MUTED)
        ang = 28 * math.sin(t * 1.6)
        _door(d, W // 2, y0 + 440, 140, 20, t)
        _jet(d, W // 2, y0 + 440, ang, 4)
    else:
        centred("Turn. Thread. Shake. Repeat.", font(52, "bold"), y0 + 170, gp.WHITE)
        centred("Open-source MicroPython games for the Waveshare RP2040 round LCD", font(32, "regular"), y0 + 250, gp.MUTED)
        f = font(40, "demi")
        url_w = f.getlength(gp.REPO) + 70
        x = (W - url_w) / 2
        d.rounded_rectangle((x, y0 + 340, x + url_w, y0 + 410), 35, fill=(30, 36, 70))
        d.text((x + 35, y0 + 351), gp.REPO, font=f, fill=gp.YELLOW)
        centred("Also on the board: Gap Glider.", font(30, "regular"), y0 + 450, gp.MUTED)
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    canvas.alpha_composite(layer)


def build_cut(frames):
    """Segments of the simulated game: (sim start, sim end, speed, caption)."""
    def first(cond):
        return next(f["t"] for f in frames if cond(f))

    t_cd = first(lambda f: f["phase"] == "countdown")
    t_play = first(lambda f: f["phase"] == "play")
    t_lv2 = first(lambda f: f["phase"] == "play" and f["level"] == 2)
    t_lv3 = first(lambda f: f["phase"] == "play" and f["level"] == 3)
    t_boom_out = first(lambda f: f["phase"] == "explode")
    t_wait = first(lambda f: f["phase"] == "wait_for_shake")
    t_end = frames[-1]["t"]
    cut = [
        (t_cd, t_play, 1, ("HOLD IT UP", "It learns your grip.",
                           "During 3-2-1 the board takes however you hold it as level.")),
        (t_play, t_play + 5.0, 1, ("TURN TO FLY", "Steer it like a wheel.",
                                   "Turn the board and the jet rolls with it. Line the wings up with the slot.")),
        (t_play + 5.0, t_play + 9.5, 1, ("READ THE RIM", "Green means go.",
                                         "Bars on the edge show the next slot early, and turn green when your wings fit.")),
        (t_play + 9.5, t_lv2 - 1.2, 2, ("READ THE RIM", "Green means go.",
                                         "Bars on the edge show the next slot early, and turn green when your wings fit.")),
        (t_lv2 - 1.2, t_lv2 + 2.8, 1, ("LEVEL UP", "Faster every 10 doors.",
                                       "Five levels of speed and tighter slots. Then it's just you and the score.")),
        (t_lv2 + 2.8, t_lv3 - 0.6, 3, ("INSIDE THE SHIP", "Blast doors, all the way down.",
                                           "Hull plates, warning lamps and light pulses, drawn live by the RP2040 in MicroPython.")),
        (t_lv3 - 0.6, t_boom_out - 1.3, 1, ("LEVEL 3", "Now the slots spin.",
                                            "Track the slot as it turns, and meet it where it will be.")),
        (t_boom_out - 1.3, t_wait + 1.2, 1, ("ONE SCRAPE", "...and it's over.",
                                             "Clip a door and the jet blows apart. Your best score is saved on the board.")),
        (t_wait + 1.2, t_end, 1, ("SHAKE TO RESTART", "No buttons. No touch.",
                                  "Give it a few firm shakes for a BOOM and the next run.")),
    ]
    for (a0, a1, _, _), (b0, _, _, _) in zip(cut, cut[1:]):
        assert a0 < a1 <= b0 + 1e-6, "segments overlap or are empty: move crash_at or the cut points"
    return cut


def main():
    frames = play(crash_at=24)
    times = np.array([f["t"] for f in frames])
    cut = build_cut(frames)
    bg = gp.make_background()
    os.makedirs(OUT, exist_ok=True)
    mp4 = os.path.join(OUT, "knife_edge_promo.mp4")

    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    enc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "slow", "-movflags", "+faststart", mp4],
                           stdin=subprocess.PIPE)

    def emit(img):
        enc.stdin.write(img.convert("RGB").tobytes())

    def frame_at(st):
        return frames[max(0, int(np.searchsorted(times, st, side="right")) - 1)]

    TITLE, END = 3.4, 4.5
    clock = 0.0
    first_fr = frame_at(cut[0][0])
    for i in range(int(TITLE * FPS)):                        # title, then the device slides in
        t = i / FPS
        c = bg.copy().convert("RGBA")
        gp.draw_stars(c, clock)
        title_card(c, t, TITLE)
        if t > TITLE - 0.4:
            k = ease((t - (TITLE - 0.4)) / 0.4)
            place_device(c, first_fr, clock, alpha=k, offset=(0, int((1 - k) * 60)))
        emit(c)
        clock += 1 / FPS

    for seg_i, (s0, s1, speed, cap) in enumerate(cut):
        dur = (s1 - s0) / speed
        n = max(1, int(round(dur * FPS)))
        same_as_before = seg_i > 0 and cut[seg_i - 1][3] == cap
        same_as_next = seg_i + 1 < len(cut) and cut[seg_i + 1][3] == cap
        for i in range(n):
            age = i / FPS
            fr = frame_at(s0 + age * speed)
            c = bg.copy().convert("RGBA")
            gp.draw_stars(c, clock)
            place_device(c, fr, clock)
            turn_chip(c, fr)
            if speed > 1:
                gp.ff_badge(c, speed)
            gp.caption(c, cap, age + (1 if same_as_before else 0), (dur - age) + (1 if same_as_next else 0))
            emit(c)
            clock += 1 / FPS

    last = frame_at(times[-1])
    for i in range(int(END * FPS)):                          # end card over the fading device
        t = i / FPS
        c = bg.copy().convert("RGBA")
        gp.draw_stars(c, clock)
        k = 1 - ease(t / 0.6)
        if k > 0:
            place_device(c, last, clock, alpha=k)
        title_card(c, t, END, end=True)
        emit(c)
        clock += 1 / FPS

    enc.stdin.close()
    enc.wait()
    print("saved", mp4, "%.1f s" % clock)

    gif = os.path.join(OUT, "knife_edge_promo.gif")
    vf = "fps=12,scale=640:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", mp4, "-vf", vf, gif], check=True)
    print("saved", gif, "%.1f MB" % (os.path.getsize(gif) / 1e6))


if __name__ == "__main__":
    main()
