"""Play Knife Edge in the simulator with an autopilot, and return every frame.

    from sim.knife_edge_play import play
    frames = play(crash_at=24)   # list of dicts: t (s), rgb, bright, phase, score, level, roll,
                                 # pitch, shaking

The simulated hand holds the board up at 70 degrees, fidgets at the start of the countdown,
then turns it like a steering wheel so the wings line up with the next slot. From `crash_at`
walls on it turns the wrong way to show a crash, then shakes the board to restart.
"""
import importlib.util
import os
import random
import sys
import tempfile

from . import board

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
HOLD_PITCH = 70.0


class Done(Exception):
    pass


def play(crash_at=24, seed=5, max_s=240):
    rng = random.Random(seed)
    random.seed(seed)
    board.clock.us = 0
    board.display.frames.clear()
    pose = board.Pose(pitch=HOLD_PITCH)
    saved = {n: sys.modules.get(n) for n in ("framebuf", "machine", "gc9a01", "qmi8658", "time", "micropython", "screen", "knife_edge_scene")}
    board.install(pose, rng)
    sys.modules.pop("knife_edge_scene", None)            # re-import it on this run's fakes
    sys.path.insert(0, os.path.join(ROOT, "games", "knife_edge"))
    spec = importlib.util.spec_from_file_location(
        "knife_edge", os.path.join(ROOT, "games", "knife_edge", "knife_edge.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)

    st = {"phase": "boot", "since": 0, "score": 0, "level": 1, "walls": [], "rounds": 0, "plane": 0.0}
    frames = []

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

    draw_scene, hud, draw_plane = g.draw_scene, g.hud, g.draw_plane

    def draw_scene_hook(walls, plane_ang, t, lv, front=None):
        st["walls"] = walls
        return draw_scene(walls, plane_ang, t, lv, front)

    def draw_plane_hook(ang, t):
        st["plane"] = ang
        return draw_plane(ang, t)

    def hud_hook(score, lv):
        st["phase"] = "play"
        st["score"], st["level"] = score, lv
        nxt = g._next_wall(st["walls"])
        if nxt is not None:
            # predict where the slot will be when it reaches the plane (it may be spinning)
            eta = (nxt[0] - g.Z_PLANE) / g.SPEEDS[lv - 1]
            aim = nxt[1] + nxt[2] * min(eta, 0.25)
            if score >= crash_at:
                aim += 50
            aim = st["plane"] + g.wrap90(aim - st["plane"])      # the nearer of the two ways
            pose.roll_target = st["level0"] + aim / g.ROLL_GAIN
        return hud(score, lv)

    g.draw_scene, g.hud, g.draw_plane = draw_scene_hook, hud_hook, draw_plane_hook

    def on_frame():
        t = board.clock.us
        el = (t - st["since"]) / 1e6
        if st["phase"] == "countdown":
            if st["rounds"] >= 2 and el > 1.0:
                raise Done
            pose.roll_target = (8 if int(el * 4) % 2 else -8) if el < 0.9 else 0.0
            st["level0"] = 0.0
        if st["phase"] == "wait_for_shake" and pose.shake == (0, 0):
            pose.shake = (t + 1_800_000, t + 3_200_000)
        if st["phase"] == "boom":
            pose.shake = (0, 0)
        if t > max_s * 1e6:
            raise Done
        frames.append({"t": t / 1e6, "rgb": board.to_rgb(board.display.glass),
                       "bright": board.display.level, "phase": st["phase"], "score": st["score"],
                       "level": st["level"], "roll": pose.roll, "pitch": pose.pitch,
                       "shaking": pose.shake[0] <= t < pose.shake[1]})

    board.display.on_frame = on_frame
    cwd = os.getcwd()
    os.chdir(tempfile.mkdtemp())
    try:
        g.main()
    except Done:
        pass
    finally:
        os.chdir(cwd)
        for n, m in saved.items():
            if m is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = m
    return frames
