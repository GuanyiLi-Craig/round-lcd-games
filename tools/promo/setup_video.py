"""The "from box to playing" video: setting the board up from a MacBook with Claude Code.

    uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/setup_video.py

Writes media/setup_with_mac.mp4 (1920x1080, 30 fps) and media/setup_with_mac.jpg (the picture the
README links from). Everything is drawn here: the laptop and terminal are illustrations, the
gameplay at the end is the real knife_edge.py in the simulator. PROMPT must match README.md.
"""
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gap_glider_promo as gp                            # noqa: E402  (also puts tools/ on the path)
import knife_edge_promo as kp                            # noqa: E402

W, H, FPS = gp.W, gp.H, gp.FPS
OUT = os.path.join(HERE, "..", "..", "media")
ease, font = gp.ease, gp.font
GREEN = (90, 220, 130)
CORAL = (232, 140, 100)

PROMPT = ("Clone https://github.com/GuanyiLi-Craig/round-lcd-games here, then follow "
          ".claude/skills/setup-board/SKILL.md in it to set up my Waveshare RP2040-Touch-LCD-1.28, "
          "which is plugged into this Mac. Deploy the games, start Knife Edge, and tell me how to play.")


def mono(size, bold=False):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", size, index=1 if bold else 0)
    except OSError:
        return ImageFont.load_default(size)


def centred(d, text, f, y, color, cx=W // 2):
    d.text((cx - f.getlength(text) / 2, y), text, font=f, fill=color)


def header(d, step, title, sub):
    """The step number, headline and one line of explanation at the top of a scene."""
    if step:
        f = font(28, "demi")
        s = "STEP %d OF 5" % step
        centred(d, s, f, 60, gp.YELLOW)
    centred(d, title, font(62, "bold"), 100, gp.WHITE)
    centred(d, sub, font(30, "regular"), 188, gp.MUTED)


def small_screen(img_rgb, d_px):
    """A round device d_px across showing a 240 x 240 screen image."""
    layer = gp.DEVICE.copy()
    scr = img_rgb.resize((2 * gp.SCREEN_R,) * 2, Image.NEAREST)
    layer.paste(scr, (gp.DC - gp.SCREEN_R, gp.DC - gp.SCREEN_R), gp.SCREEN_MASK)
    layer.alpha_composite(gp.GLASS)
    return layer.resize((int(d_px * gp.DEV / 808),) * 2, Image.LANCZOS)


def hello_screen():
    """What tools/check_board.py draws."""
    img = Image.new("RGB", (240, 240), (10, 12, 30))
    d = ImageDraw.Draw(img)
    for i, c in enumerate(((255, 60, 60), (255, 205, 40), (80, 230, 110), (70, 200, 210), (185, 140, 245))):
        r = 118 - i * 12
        d.ellipse((120 - r, 120 - r, 120 + r, 120 + r), outline=c, width=8)
    d.ellipse((62, 62, 178, 178), fill=(10, 12, 30))
    t = gp.pixel_text("HELLO", 4, (255, 255, 255))
    img.paste(t, (120 - t.width // 2, 104), t)
    t = gp.pixel_text("setup ok", 1, (150, 160, 195))
    img.paste(t, (120 - t.width // 2, 142), t)
    return img


def paste_c(canvas, layer, cx, cy, alpha=1.0):
    if alpha < 1:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    canvas.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


# ---------------------------------------------------------------- scenes (t: seconds into the scene)

def scene_title(c, d, t):
    title = gp.pixel_text("FROM BOX TO PLAYING", 8, gp.YELLOW)
    c.alpha_composite(title, ((W - title.width) // 2, 250))
    centred(d, "Set up the round LCD games with a MacBook and Claude Code", font(46, "medium"), 380, gp.WHITE)
    paste_c(c, small_screen(kp_frames_still(), 340), W / 2, 700 + 8 * math.sin(t * 3))


def scene_buy(c, d, t):
    header(d, 1, "Get the board", "A Waveshare RP2040-Touch-LCD-1.28 and a USB-C cable that carries data")
    k = ease(t / 0.8)
    # an open box with the board rising out of it
    bx, by = 640, 700
    d.polygon([(bx - 270, by - 40), (bx + 270, by - 40), (bx + 230, by + 230), (bx - 230, by + 230)], fill=(150, 112, 76))
    d.polygon([(bx - 270, by - 40), (bx - 350, by - 130), (bx - 90, by - 130), (bx, by - 40)], fill=(176, 136, 96))
    d.polygon([(bx + 270, by - 40), (bx + 350, by - 130), (bx + 90, by - 130), (bx, by - 40)], fill=(176, 136, 96))
    paste_c(c, small_screen(Image.new("RGB", (240, 240), (8, 9, 14)), 300), bx, by - 20 - 190 * k)
    d = ImageDraw.Draw(c)
    d.rectangle((bx - 262, by + 40, bx + 262, by + 232), fill=(160, 120, 82))
    centred(d, "RP2040-Touch-LCD-1.28", font(34, "demi"), by + 110, (60, 40, 24), cx=bx)
    # the cable
    pts = [(1160 + 300 * u, 640 + 120 * math.sin(u * 2 * math.pi) * (1 - 0.3 * u)) for u in [i / 60 for i in range(61)]]
    d.line(pts, fill=(200, 205, 220), width=18, joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.rounded_rectangle((x - 44, y - 24, x + 44, y + 24), 14, fill=(120, 126, 146))
    centred(d, "USB-C data cable", font(32, "demi"), 800, gp.WHITE, cx=1310)
    centred(d, "charge-only cables won't work", font(26, "regular"), 846, gp.MUTED, cx=1310)


def laptop(d, x, y):
    """A plain laptop, its screen's top-left corner near (x, y). Returns the left port position."""
    d.rounded_rectangle((x, y, x + 760, y + 480), 22, fill=(70, 74, 88))
    d.rounded_rectangle((x + 18, y + 18, x + 742, y + 462), 8, fill=(18, 22, 44))
    d.polygon([(x - 80, y + 482), (x + 840, y + 482), (x + 800, y + 526), (x - 40, y + 526)], fill=(150, 156, 172))
    d.rectangle((x + 300, y + 482, x + 460, y + 496), fill=(112, 118, 134))
    return (x - 62, y + 506)


def scene_plug(c, d, t):
    header(d, 2, "Plug it into your MacBook", "That's all the wiring there is. The screen may already show a factory demo.")
    port = laptop(d, 880, 340)
    k = ease(t / 1.2)
    end = (port[0] - 220 * (1 - k), port[1])
    dev = (400, 560)
    pts = []
    p0, p1, p2, p3 = (dev[0], dev[1] + 170), (dev[0], 940), (end[0] - 220, 880), end
    for i in range(41):
        u = i / 40
        pts.append(tuple((1 - u) ** 3 * p0[j] + 3 * (1 - u) ** 2 * u * p1[j] + 3 * (1 - u) * u * u * p2[j] + u ** 3 * p3[j]
                         for j in (0, 1)))
    d.line(pts, fill=(200, 205, 220), width=14, joint="curve")
    d.rounded_rectangle((end[0] - 40, end[1] - 14, end[0] + 8, end[1] + 14), 6, fill=(120, 126, 146))
    on = t > 1.3
    screen = Image.new("RGB", (240, 240), (30, 40, 90) if on else (8, 9, 14))
    if on:
        txt = gp.pixel_text("demo", 4, (255, 255, 255))
        screen.paste(txt, (120 - txt.width // 2, 104), txt)
        centred(ImageDraw.Draw(c), "connected", font(30, "demi"), 900, GREEN, cx=1260)
    paste_c(c, small_screen(screen, 340), *dev)


TERM = (260, 260, 1660, 960)


def terminal(d, lines, size=30):
    """A terminal window. lines: (text, colour, bold)."""
    x0, y0, x1, y1 = TERM
    d.rounded_rectangle(TERM, 20, fill=(14, 17, 30), outline=(70, 76, 100), width=2)
    for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
        d.ellipse((x0 + 24 + i * 34, y0 + 20, x0 + 44 + i * 34, y0 + 40), fill=col)
    centred(d, "Terminal", font(24, "demi"), y0 + 14, gp.MUTED)
    y = y0 + 84
    for text, col, bold in lines:
        d.text((x0 + 40, y), text, font=mono(size, bold), fill=col)
        y += int(size * 1.62)


def typed(text, t, start, cps):
    return text[:max(0, int((t - start) * cps))]


def scene_claude(c, d, t):
    header(d, 3, "Start Claude Code", "Install it once from claude.com/claude-code and sign in, then open Terminal")
    a = "mkdir games && cd games"
    b = "claude"
    lines = [("% " + typed(a, t, 0.5, 18), gp.WHITE, False)]
    if t > 2.1:
        lines.append(("% " + typed(b, t, 2.3, 10), gp.WHITE, False))
    if t > 3.4:
        lines += [("", gp.WHITE, False), ("Claude Code", CORAL, True),
                  ("> " + ("_" if int(t * 2) % 2 else " "), gp.WHITE, False)]
    terminal(d, lines)


def wrap_chars(text, n):
    out, cur = [], ""
    for w in text.split(" "):
        while len(w) > n:                       # a long URL or path: break it
            take = n - len(cur) - (1 if cur else 0)
            out.append((cur + " " if cur else "") + w[:take])
            w, cur = w[take:], ""
        if len(cur) + len(w) + (1 if cur else 0) <= n:
            cur = (cur + " " + w) if cur else w
        else:
            out.append(cur)
            cur = w
    return out + [cur]


PROMPT_LINES = wrap_chars(PROMPT, 68)


def scene_prompt(c, d, t):
    header(d, 4, "Paste this one prompt", "It's in the README, ready to copy")
    n = int(max(0.0, t - 0.5) * 75)
    lines = [("Claude Code", CORAL, True), ("", gp.WHITE, False)]
    for i, ln in enumerate(PROMPT_LINES):
        if n <= 0:
            break
        lines.append((("> " if i == 0 else "  ") + ln[:n], gp.WHITE, False))
        n -= len(ln)
    terminal(d, lines, 32)


WORK = [(0.4, "Cloning round-lcd-games"),
        (1.6, "Finding the board on USB"),
        (2.8, "Installing MicroPython (first time only)"),
        (9.4, "Copying the drivers and games"),
        (10.8, "Checking the screen and motion sensor"),
        (13.6, "Starting Knife Edge")]


def scene_work(c, d, t):
    if 3.4 <= t < 9.4:                          # the one step that needs hands
        header(d, 5, "The one thing to do on the board", "A new board needs MicroPython: say yes to the download, then press two buttons")
        bx, by = W // 2, 620
        d.ellipse((bx - 280, by - 280, bx + 280, by + 280), fill=(26, 72, 52), outline=(90, 96, 112), width=14)
        centred(d, "back of the board", font(30, "regular"), by - 30, (170, 210, 190))
        u = t - 3.4
        boot = 0.8 < u < 4.4
        reset = 1.8 < u < 2.8
        for x, name, down in ((bx - 130, "BOOT", boot), (bx + 130, "RESET", reset)):
            r = 44 if down else 54
            d.ellipse((x - 62, by + 90 - 62, x + 62, by + 90 + 62), fill=(60, 66, 80))
            d.ellipse((x - r, by + 90 - r, x + r, by + 90 + r), fill=gp.YELLOW if down else (180, 186, 200))
            centred(d, name, font(34, "bold"), by + 170, gp.WHITE, cx=x)
        for i, s in enumerate(("1. Hold BOOT", "2. Press and release RESET", "3. Let go of BOOT")):
            on = u > (0.8, 1.8, 4.4)[i]
            d.text((1340, 520 + i * 70), s, font=font(36, "demi"), fill=gp.WHITE if on else (90, 98, 130))
        return
    header(d, 5, "Claude does the rest", "Approve the commands it asks to run")
    lines = [("Claude Code", CORAL, True), ("", gp.WHITE, False)]
    for i, (at, text) in enumerate(WORK):
        if t < at:
            break
        until = WORK[i + 1][0] if i + 1 < len(WORK) else at + 1.2
        done = t >= until
        mark = "[ok] " if done else "[" + "|/-\\"[int(t * 8) % 4] + "]  "
        lines.append((mark + text, GREEN if done else gp.WHITE, False))
    if t > 12.4:
        lines += [("", gp.WHITE, False), ("Do you see coloured rings and HELLO on the screen?", gp.YELLOW, True)]
        if t > 13.2:
            lines.append(("> yes", gp.WHITE, False))
    terminal(d, lines, 30)
    if 11.6 < t:
        a = ease((t - 11.6) / 0.5)
        screen = hello_screen() if t < 14.4 else kp_frames_still()
        paste_c(c, small_screen(screen, 330), 1440, 510, a)
    d = ImageDraw.Draw(c)
    centred(d, "Illustration: Claude's own messages will be worded differently.", font(22, "regular"), 1000, (100, 108, 140))


def scene_end(c, d, t):
    title = gp.pixel_text("PLAY!", 12, gp.YELLOW)
    c.alpha_composite(title, ((W - title.width) // 2, 270))
    centred(d, "Knife Edge and Gap Glider, tilt and shake, no buttons needed", font(40, "medium"), 430, gp.WHITE)
    f = font(40, "demi")
    url_w = f.getlength(gp.REPO) + 70
    x = (W - url_w) / 2
    d.rounded_rectangle((x, 560, x + url_w, 630), 35, fill=(30, 36, 70))
    d.text((x + 35, 571), gp.REPO, font=f, fill=gp.YELLOW)
    centred(d, "The setup prompt is at the top of the README.", font(30, "regular"), 680, gp.MUTED)


# ---------------------------------------------------------------- the game at the end

_game = []


def game_frames():
    if not _game:
        _game.extend(kp.play(crash_at=24))
    return _game


def kp_frames_still():
    fr = next(f for f in game_frames() if f["phase"] == "play" and f["score"] == 2)
    return Image.fromarray(fr["rgb"])


def scene_play(c, d, t):
    frames = game_frames()
    start = next(f["t"] for f in frames if f["phase"] == "countdown")
    times = [f["t"] for f in frames]
    fr = frames[max(0, int(np.searchsorted(times, start + t, side="right")) - 1)]
    kp.place_device(c, fr, t)
    kp.turn_chip(c, fr)
    if t < 3.0:
        cap = ("AND PLAY", "Hold it up.", "The countdown learns how you hold it.")
        gp.caption(c, cap, t, 3.0 - t)
    else:
        cap = ("AND PLAY", "Turn it like a wheel.", "Line the wings up with the slot. Crash? Shake it hard to fly again.")
        gp.caption(c, cap, t - 3.0, 12.0 - t)


SCENES = [(scene_title, 3.5), (scene_buy, 4.5), (scene_plug, 4.5), (scene_claude, 5.5), (scene_prompt, 7.0),
          (scene_work, 17.0), (scene_play, 12.0), (scene_end, 5.0)]


def render(scene, t, dur, bg, clock):
    c = bg.copy().convert("RGBA")
    gp.draw_stars(c, clock)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    scene(layer, ImageDraw.Draw(layer), t)
    a = ease(t / 0.35) * (1 if scene is scene_end else ease((dur - t) / 0.35))
    if a < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    c.alpha_composite(layer)
    return c.convert("RGB")


def main():
    bg = gp.make_background()
    os.makedirs(OUT, exist_ok=True)
    mp4 = os.path.join(OUT, "setup_with_mac.mp4")
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    enc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "slow", "-movflags", "+faststart", mp4],
                           stdin=subprocess.PIPE)
    clock = 0.0
    for scene, dur in SCENES:
        for i in range(int(dur * FPS)):
            enc.stdin.write(render(scene, i / FPS, dur, bg, clock).tobytes())
            clock += 1 / FPS
    enc.stdin.close()
    enc.wait()
    print("saved", mp4, "%.1f s" % clock)

    poster = render(scene_title, 1.5, 3.5, bg, 1.5)
    d = ImageDraw.Draw(poster)
    d.ellipse((W - 330, H - 330, W - 130, H - 130), fill=(255, 205, 40))
    d.polygon([(W - 255, H - 285), (W - 255, H - 175), (W - 170, H - 230)], fill=(14, 17, 30))
    poster.resize((960, 540), Image.LANCZOS).save(os.path.join(OUT, "setup_with_mac.jpg"), quality=88)
    print("saved poster")


if __name__ == "__main__":
    main()
