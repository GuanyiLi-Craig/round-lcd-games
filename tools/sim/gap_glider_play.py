"""Play Gap Glider in the simulator with an autopilot, and return every frame.

    from sim.gap_glider_play import play
    frames = play(crash_at=17)   # list of dicts: t (s), rgb (240x240x3), bright, phase, score,
                                 # level, pitch (degrees), shaking

The autopilot holds the board at a comfortable 35 degrees for the countdown (after a little
fidget, so the "hold still" warning shows), then tips it so the bird lines up with the next
opening. From `crash_at` points on it aims at the block instead, to show a crash, then shakes
the board to restart. The game file runs unchanged; only the board around it is simulated.
"""
import importlib.util
import os
import random
import sys
import tempfile

from . import board

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
LEVEL_ANGLE = 35.0


class Done(Exception):
    pass


def play(crash_at=17, seed=7, max_s=180):
    rng = random.Random(seed)
    random.seed(seed)
    board.clock.us = 0
    pose = board.Pose(pitch=22.0)
    saved = {n: sys.modules.get(n) for n in ("framebuf", "machine", "gc9a01", "qmi8658", "time", "micropython", "screen")}
    board.install(pose, rng)
    spec = importlib.util.spec_from_file_location(
        "gap_glider", os.path.join(ROOT, "games", "gap_glider", "gap_glider.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)

    st = {"phase": "boot", "since": 0, "score": 0, "level": 1, "blocks": [], "rounds": 0}
    frames = []
    reach = (g.WORLD_BOTTOM - g.WORLD_TOP) / 2

    def phase(name, fn):
        def wrapped(*a, **k):
            st["phase"], st["since"] = name, board.clock.us
            if name == "countdown":
                st["rounds"] += 1
                st["score"], st["level"] = 0, 1
            return fn(*a, **k)
        return wrapped

    for name in ("countdown", "explode", "game_over", "wait_for_shake", "boom"):
        setattr(g, name, phase(name, getattr(g, name)))
    g.play = phase("play", g.play)          # play() calls countdown() first, which resets the phase

    draw_scene, hud = g.draw_scene, g.hud

    def draw_scene_hook(scroll, cam, blocks):
        st["blocks"] = blocks
        return draw_scene(scroll, cam, blocks)

    def hud_hook(score, cam, lv):
        st["phase"] = "play"
        st["score"], st["level"] = score, lv
        ahead = [b for b in st["blocks"] if b[0] + g.BLOCK_W >= g.CX - g.BIRD_R - 4]
        if ahead:
            b = ahead[0]
            aim = b[1]
            if score >= crash_at:
                aim = b[1] - b[2] / 2 - 14          # into the top block
            pose.target = LEVEL_ANGLE - aim / reach * g.MAX_TILT
        return hud(score, cam, lv)

    g.draw_scene, g.hud = draw_scene_hook, hud_hook

    def on_frame():
        t = board.clock.us
        el = (t - st["since"]) / 1e6
        if st["phase"] == "countdown":
            if st["rounds"] >= 2 and el > 1.0:
                raise Done
            # settle into the grip: a little fidget, then steady
            pose.target = LEVEL_ANGLE + (6 * (1 if int(el * 4) % 2 else -1) if el < 0.9 else 0)
        if st["phase"] == "wait_for_shake" and pose.shake == (0, 0):
            pose.shake = (t + 1_800_000, t + 3_200_000)
        if st["phase"] == "boom":
            pose.shake = (0, 0)
        if t > max_s * 1e6:
            raise Done
        frames.append({"t": t / 1e6, "rgb": board.to_rgb(board.display.glass),
                       "bright": board.display.level, "phase": st["phase"],
                       "score": st["score"], "level": st["level"], "pitch": pose.pitch,
                       "shaking": pose.shake[0] <= t < pose.shake[1]})

    board.display.on_frame = on_frame
    cwd = os.getcwd()
    os.chdir(tempfile.mkdtemp())             # the game saves its best score in the current folder
    try:
        g.main()
    except Done:
        pass
    finally:
        os.chdir(cwd)
        for n, m in saved.items():          # give the real time module back
            if m is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = m
    return frames


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    fr = play()
    print(len(fr), "frames,", "%.1f s" % fr[-1]["t"])
