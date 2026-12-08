"""Knife Edge's scenery: the ship's tunnel, the blast doors and the jet.

Kept apart from knife_edge.py so each file compiles in the memory the board has left once the
115 KB frame buffer is allocated (the compiler holds a whole file's parse tree at once).
Floats are slow on this chip, so the busy parts are viper (integer) code or use tables worked
out once at import.
"""
import array
import math
import micropython
from gc9a01 import WIDTH, HEIGHT, rgb
from screen import buf, fb

# World (z is distance ahead; 1 world unit at z = 1 is F pixels on screen)
F = 120.0
Z_PLANE = 1.0         # the plane flies this far ahead of the camera
Z_FAR = 9.0           # walls appear here
Z_GONE = 0.3          # and are dropped once this close to the camera
WALL_GAP = 3.4        # distance between walls
WALL_R = 1.3          # wall radius
SLOT_HL = 0.78        # slot half-length (the wings' half-span is SPAN)
SPAN = 0.5
THICK = 0.035         # wing half-thickness

CX, CY = WIDTH // 2, HEIGHT // 2

SKY = rgb(8, 10, 18)              # tunnel interior; shade() fades colours towards (8, 10, 18)
SEAM = rgb(34, 40, 58)
END_GLOW = rgb(190, 225, 255)
END_HALO = rgb(40, 60, 95)
RIB = (120, 132, 160)
LAMP = (255, 170, 60)
PLATE_A = (46, 52, 70)            # hull plating between ribs, two alternating tones
PLATE_B = (36, 41, 56)
VENT = (14, 16, 24)
CONDUIT = (50, 120, 160)
PULSE = (170, 240, 255)
BOLT = (150, 158, 178)
HAZARD_DARK = (24, 24, 30)
# Blast doors: (metal, accent stripe)
WALL_COLORS = (((96, 104, 124), (255, 150, 40)), ((104, 98, 116), (230, 60, 60)), ((88, 106, 118), (70, 200, 230)))
FIT = rgb(80, 230, 110)
MISS = rgb(255, 120, 70)
HULL = rgb(196, 202, 216)
HULL_DARK = rgb(112, 120, 140)
CANOPY = rgb(40, 90, 150)
NOZZLE = rgb(56, 58, 68)
JET = rgb(140, 210, 255)
JET_HOT = rgb(225, 245, 255)
JET_HALO = rgb(30, 70, 120)
FLAME = rgb(255, 170, 50)
TIP_L = rgb(255, 60, 60)
TIP_R = rgb(60, 255, 120)
PLANE = HULL
WHITE = rgb(255, 255, 255)
BLACK = rgb(0, 0, 0)
TEXT = rgb(230, 235, 250)
DIM = rgb(140, 150, 185)
YELLOW = rgb(255, 205, 40)
RED = rgb(255, 60, 60)
PANEL = rgb(22, 26, 54)
EDGE = rgb(46, 56, 100)


def shade(c, k):
    """Colour c (r, g, b) faded into the dark of the tunnel by k (0 = full colour, 1 = gone;
    below 0 lightens it)."""
    return rgb(*(max(0, min(255, int(v + (d - v) * k))) for v, d in zip(c, (8, 10, 18))))

# ---------------------------------------------------------------- scenery

# The inside of a ship: a round tunnel of hull plates. Ribs every RIB_GAP world units rush
# towards you; between them the plating alternates two tones, so the bands of the tunnel read
# as depth. Seams run along it, two glowing conduits carry light pulses towards you, vents and
# warning lamps sit on the ribs, and there's a light at the far end. Colours, directions and the
# fog are worked out once here: floats are slow on this chip.
RIB_GAP = 1.0
VIS = 121                         # radius of the round screen: nothing beyond it shows
SEAMS = 12
_SEAM = [(int(256 * math.cos(2 * math.pi * (i + 0.5) / SEAMS)), int(256 * math.sin(2 * math.pi * (i + 0.5) / SEAMS)))
         for i in range(SEAMS)]
CONDUITS = (2, 8)                 # seams that carry a conduit (lower right and upper left)
LAMPS = (0, 3, 6, 9)
VENTS = (1, 5, 7, 11)
FOG_STEPS = 16


def _fogged(c, near, far):
    return [shade(c, near + (far - near) * i / (FOG_STEPS - 1)) for i in range(FOG_STEPS)]


_RIB_COL = _fogged(RIB, 0.25, 0.95)
_PLATE = (_fogged(PLATE_A, 0.0, 0.9), _fogged(PLATE_B, 0.0, 0.9))
_VENT_COL = _fogged(VENT, 0.0, 0.6)
_CONDUIT_COL = _fogged(CONDUIT, 0.1, 0.9)
_PULSE_COL = _fogged(PULSE, 0.0, 0.8)
_LAMP_ON = _fogged(LAMP, 0.0, 0.8)
_LAMP_OFF = _fogged(LAMP, 0.55, 0.95)
_R_END = int(F * WALL_R / Z_FAR)
# Door colours by fog step: (metal, accent stripe, slot frame) per door, plus the shared bevel and bolts.
_DOOR = {c: (_fogged(c[0], 0.0, 0.85), _fogged(c[1], 0.0, 0.85), _fogged(c[0], -0.5, 0.35)) for c in WALL_COLORS}
_BEVEL_HI = _fogged((200, 208, 226), 0.0, 0.85)
_BEVEL_LO = _fogged((20, 22, 30), 0.0, 0.6)
_BOLT_COL = _fogged(BOLT, 0.0, 0.85)
travel = 0.0


def move_tunnel(dz):
    global travel
    travel = (travel + dz) % (RIB_GAP * 4)


def _fog(z):
    f = int((z - 1.0) * (FOG_STEPS - 1) / (Z_FAR - 1.0))
    return 0 if f < 0 else (FOG_STEPS - 1 if f >= FOG_STEPS else f)


_RQ = int(F * WALL_R * 256)            # rib radius = _RQ / z, with z in 1/256 units
_ZQ_FAR, _ZQ_GONE, _RIBQ = int(Z_FAR * 256), int(Z_GONE * 256), int(RIB_GAP * 256)
_FOG_DIV = int((Z_FAR - 1.0) * 256)


def _ribs():
    """(z x 256, radius, fog step, rib number) for every rib on screen, near to far.
    Small integers only: float maths allocates and is slow here."""
    tq = int(travel * 256)
    phase = tq % _RIBQ
    n = tq // _RIBQ + 1
    out = []
    zq = _RIBQ - phase
    while zq <= _ZQ_FAR:
        if zq >= _ZQ_GONE:
            r = _RQ // zq
            if r <= 400:
                f = (zq - 256) * (FOG_STEPS - 1) // _FOG_DIV
                out.append((zq, r, 0 if f < 0 else (FOG_STEPS - 1 if f >= FOG_STEPS else f), n))
        zq += _RIBQ
        n += 1
    return out


def draw_tunnel(t, hidden=False):
    """hidden: a door already fills the screen, so only the far end shows through its slot."""
    ribs = _ribs()
    if hidden:
        fb.fill(SKY)
    else:
        # plating: discs from near to far, each band the colour of the plates beyond that rib
        # Only radius VIS is on the round screen: a disc bigger than that is just the fill colour.
        n = ribs[0][3] if ribs else 0
        col = _PLATE[n % 2][0]
        for z, r, f, n in ribs:
            if r > VIS:
                col = _PLATE[(n + 1) % 2][f]
            elif r >= 24:                          # further in the fog hides the bands
                if col is not None:
                    fb.fill(col)
                    col = None
                fb.ellipse(CX, CY, r, r, _PLATE[(n + 1) % 2][f], True)
        if col is not None:
            fb.fill(col)
    fb.ellipse(CX, CY, _R_END + 4, _R_END + 4, END_HALO, True)
    fb.ellipse(CX, CY, _R_END - 7, _R_END - 7, END_GLOW, True)
    for c, s in _SEAM:
        fb.line(CX + (c * _R_END >> 8), CY + (s * _R_END >> 8), CX + (c * 175 >> 8), CY + (s * VIS >> 8), SEAM)
    if hidden:
        return
    for i in CONDUITS:                             # conduits: a pair of lines a little apart
        c, s = _SEAM[i]
        for off in (-3, 3):
            ox, oy = (-s * off) >> 8, (c * off) >> 8
            fb.line(CX + (c * _R_END >> 8), CY + (s * _R_END >> 8),
                    CX + (c * VIS >> 8) + ox, CY + (s * VIS >> 8) + oy, _CONDUIT_COL[4])
    blink = int(t * 4) % 2
    for z, r, f, n in reversed(ribs):              # far to near
        if r > VIS + 4:
            continue
        fb.ellipse(CX, CY, r, r, _RIB_COL[f])
        if r > 60:
            fb.ellipse(CX, CY, r - 1, r - 1, _RIB_COL[f])
        if r < 24:                                 # lamps and vents only on the nearer ribs
            continue
        size = 2 if r < 50 else (3 if r < 100 else 4)
        rr = r - size
        lamp = (_LAMP_ON if (n + blink) % 2 else _LAMP_OFF)[f]
        for i in LAMPS:
            c, s = _SEAM[i]
            fb.fill_rect(CX + (c * rr >> 8) - 1, CY + (s * rr >> 8) - 1, size, size, lamp)
        if r > 35:                                 # vents: dark slots on the rib
            vw, vh = r // 9, max(2, r // 28)
            for i in VENTS:
                c, s = _SEAM[i]
                fb.fill_rect(CX + (c * (r - 2 * size) >> 8) - vw // 2, CY + (s * (r - 2 * size) >> 8) - vh // 2,
                             vw, vh, _VENT_COL[f])
    for k in range(3):                             # light pulses racing along the conduits
        z = Z_FAR - ((t * 9.0 + k * 3.0) % (Z_FAR - 0.6))
        r = int(F * WALL_R / z)
        if r > VIS:
            continue
        f = _fog(z)
        size = 2 if r < 60 else 4
        for i in CONDUITS:
            c, s = _SEAM[i]
            fb.fill_rect(CX + (c * r >> 8) - size // 2, CY + (s * r >> 8) - size // 2, size, size, _PULSE_COL[f])


def slot_corners(z, ang, hw):
    s = F / z
    a = math.radians(ang)
    c, sn = math.cos(a), math.sin(a)
    hl, hwp = SLOT_HL * s, hw * s
    out = array.array("h", [0] * 8)
    for i, (u, v) in enumerate(((-hl, -hwp), (hl, -hwp), (hl, hwp), (-hl, hwp))):
        out[2 * i] = int(u * c - v * sn)
        out[2 * i + 1] = int(u * sn + v * c)
    return out


@micropython.viper
def _wall_rows(hline, cx: int, cy: int, r: int, col: int,
               a1l: int, a1h: int, b1: int, a2l: int, a2h: int, b2: int):
    """Fill the disc of radius r around (cx, cy) except the slot, with two hlines per row.
    The slot on row cy + d covers x - cx from max(a1l + b1*d, a2l + b2*d) to
    min(a1h + b1*d, a2h + b2*d), all in 1/256 pixel. Integers only: floats are slow here."""
    r2 = r * r
    dx = r
    dy = 0
    while dy <= r:
        while dx > 0 and dx * dx + dy * dy > r2:
            dx -= 1
        for k in range(2):
            d = dy if k == 0 else 0 - dy
            if k == 1 and dy == 0:
                break
            y = cy + d
            if y < 0 or y >= 240:
                continue
            xa = cx - dx
            xb = cx + dx
            if xa < 0:
                xa = 0
            if xb > 239:
                xb = 239
            lo = a1l + b1 * d
            hi = a1h + b1 * d
            lo2 = a2l + b2 * d
            hi2 = a2h + b2 * d
            if lo2 > lo:
                lo = lo2
            if hi2 < hi:
                hi = hi2
            if lo > hi:
                e1 = xb
                s2 = xb + 1
            else:
                e1 = cx + (0 - ((0 - lo) >> 8)) - 1      # left of the slot (ceil of lo)
                s2 = cx + (hi >> 8) + 1                  # right of the slot
                if e1 > xb:
                    e1 = xb
                if s2 < xa:
                    s2 = xa
            if e1 >= xa:
                hline(xa, y, e1 - xa + 1, col)          # framebuf fills the span in C
            if s2 <= xb:
                hline(s2, y, xb - s2 + 1, col)
        dy += 1


def draw_wall(w, hw, front):
    """A round wall with its slot cut out, so whatever is behind shows through the slot."""
    z, ang, color = w[0], w[1], w[4]
    s = F / z
    R = WALL_R * s
    if R < 2:
        return
    hl, hwp = SLOT_HL * s, hw * s
    a = math.radians(ang)
    c, sn = math.cos(a), math.sin(a)
    if abs(c) < 0.002:                             # keep the divisions below finite
        c = 0.002 if c >= 0 else -0.002
    if abs(sn) < 0.002:
        sn = 0.002 if sn >= 0 else -0.002
    # Slot: |c*x + sn*d| <= hl and |-sn*x + c*d| <= hwp, solved for x on each row d.
    k = 256
    a1, b1 = hl / abs(c), -sn / c
    a2, b2 = hwp / abs(sn), c / sn
    f = int(max(0.0, min(1.0, (z - 1.5) / (Z_FAR - 1.5))) * (FOG_STEPS - 1) + 0.5)
    metal, accent, frame = _DOOR[color]
    _wall_rows(fb.hline, CX, CY, min(int(R), 400), metal[f],
               int(-a1 * k), int(a1 * k), int(b1 * k), int(-a2 * k), int(a2 * k), int(b2 * k))
    Ri = int(R)
    if Ri < VIS + 3:                               # bevelled rim: lit from the top left
        hi_c, lo_c = _BEVEL_HI[f], _BEVEL_LO[f]
        for d in range(1 if Ri < 40 else 2):
            fb.ellipse(CX, CY, Ri - d, Ri - d, hi_c, False, 0b0010)
            fb.ellipse(CX, CY, Ri - d, Ri - d, lo_c, False, 0b1000)
    if R < 30:
        fb.ellipse(CX, CY, int(R * 0.86), int(R * 0.86), accent[f])
    elif R < VIS / 0.72:                           # anything further out is off the round screen
        if R < VIS / 0.82:
            _hazard(R, accent[f])
        bolt = _BOLT_COL[f]
        rb = int(R * 0.72)
        bs = 2 if R < 90 else 3
        for i in range(0, _N_HAZ, 2):              # bolts between the slot and the stripe
            c, s = _HAZ[i]
            fb.fill_rect(CX + (c * rb >> 8) - 1, CY + (s * rb >> 8) - 1, bs, bs, bolt)
    if R > 25 or front is not None:
        corners = slot_corners(z, ang, hw)
        if R > 25:                                 # the slot's own frame, a shade lighter
            fb.poly(CX, CY, corners, frame[f])
        if front is not None:                      # the next wall: slot outline says fit / no fit
            fb.poly(CX, CY, corners, FIT if front else MISS)


# Hazard stripe: slanted accent chevrons on a ring at 0.82-0.92 of the door's radius.
_N_HAZ = 24
_HAZ = [(int(256 * math.cos(2 * math.pi * i / _N_HAZ)), int(256 * math.sin(2 * math.pi * i / _N_HAZ)))
        for i in range(_N_HAZ + 2)]
_HAZ_TAB = array.array("i", [v for cs in _HAZ for v in cs])
_quad = array.array("i", [0] * 12)


def _hazard(R, col):
    _hazard_fill(buf, _HAZ_TAB, _quad, _N_HAZ, int(R * 0.82), int(R * 0.92), col)


@micropython.viper
def _hazard_fill(dst, tab, q, n: int, r0: int, r1: int, col: int):
    """Every other segment of the ring r0..r1 as a slanted quad (inner edge from angle i to i+1,
    outer edge from i+1 to i+2), scan-filled straight into the 240 x 240 frame buffer.
    q holds the quad's 4 corners, then each edge's slope (x per row, x 256)."""
    px = ptr16(dst)
    t = ptr32(tab)
    p = ptr32(q)
    i = 0
    while i < n:
        p[0] = (t[2 * i] * r0) >> 8
        p[1] = (t[2 * i + 1] * r0) >> 8
        p[2] = (t[2 * i + 2] * r0) >> 8
        p[3] = (t[2 * i + 3] * r0) >> 8
        p[4] = (t[2 * i + 4] * r1) >> 8
        p[5] = (t[2 * i + 5] * r1) >> 8
        p[6] = (t[2 * i + 2] * r1) >> 8
        p[7] = (t[2 * i + 3] * r1) >> 8
        y0 = p[1]
        y1 = p[1]
        for k in range(4):
            ya = p[2 * k + 1]
            if ya < y0:
                y0 = ya
            if ya > y1:
                y1 = ya
            k2 = k + 1
            if k2 == 4:
                k2 = 0
            yb = p[2 * k2 + 1]
            if yb != ya:
                p[8 + k] = ((p[2 * k2] - p[2 * k]) << 8) // (yb - ya)
        if y0 < -120:
            y0 = -120
        if y1 > 119:
            y1 = 119
        y = y0
        while y <= y1:
            xl = 9999
            xr = -9999
            for k in range(4):
                xa = p[2 * k]
                ya = p[2 * k + 1]
                k2 = k + 1
                if k2 == 4:
                    k2 = 0
                yb = p[2 * k2 + 1]
                if ya == yb:
                    if y == ya:
                        xb = p[2 * k2]
                        if xa < xl:
                            xl = xa
                        if xb < xl:
                            xl = xb
                        if xa > xr:
                            xr = xa
                        if xb > xr:
                            xr = xb
                elif (ya <= y and y <= yb) or (yb <= y and y <= ya):
                    x = xa + (((y - ya) * p[8 + k]) >> 8)
                    if x < xl:
                        xl = x
                    if x > xr:
                        xr = x
            if xl < -120:
                xl = -120
            if xr > 119:
                xr = 119
            row = (y + 120) * 240 + 120
            x = xl
            while x <= xr:
                px[row + x] = col
                x += 1
            y += 1
        i += 2


@micropython.viper
def _rotate(dst, src, n: int, c: int, s: int):
    """dst = src (x, y pairs, signed 16-bit) turned by the angle with cos c and sin s (x 1024)."""
    d = ptr16(dst)
    p = ptr16(src)
    for i in range(n):
        u = int(p[2 * i])
        v = int(p[2 * i + 1])
        if u > 32767:
            u -= 65536
        if v > 32767:
            v -= 65536
        d[2 * i] = ((u * c - v * s) >> 10) & 0xFFFF
        d[2 * i + 1] = ((u * s + v * c) >> 10) & 0xFFFF


_SPAN = int(SPAN * F / Z_PLANE)
# The jet from behind, in pixels, x along the right wing, y down the screen.
_WING = array.array("h", (-_SPAN, -1, -11, -4, 11, -4, _SPAN, -1, _SPAN, 2, 11, 5, -11, 5, -_SPAN, 2))
_FIN_L = array.array("h", (-4, -6, -8, -6, -13, -15, -10, -16))
_FIN_R = array.array("h", (4, -6, 8, -6, 13, -15, 10, -16))
_HULL = array.array("h", (-12, 0, -9, -7, 0, -10, 9, -7, 12, 0, 9, 7, 0, 9, -9, 7))
# Points that get a circle or a light: canopy, left engine, right engine, left tip, right tip.
_SPOTS = array.array("h", (0, -7, -5, 4, 5, 4, -_SPAN, 0, _SPAN, 0))
_w = array.array("h", _WING)
_t = array.array("h", _FIN_L)
_h = array.array("h", _HULL)
_p = array.array("h", _SPOTS)


def draw_plane(ang, t):
    """A jet seen from behind: tapered wings, a hull with a canopy, twin canted tail fins and two
    engines glowing at you. Turned `ang` degrees clockwise."""
    a = math.radians(ang)
    c, s = int(1024 * math.cos(a)), int(1024 * math.sin(a))
    _rotate(_w, _WING, 8, c, s)
    fb.poly(CX, CY, _w, HULL, True)
    _rotate(_t, _FIN_L, 4, c, s)
    fb.poly(CX, CY, _t, HULL_DARK, True)
    _rotate(_t, _FIN_R, 4, c, s)
    fb.poly(CX, CY, _t, HULL_DARK, True)
    _rotate(_h, _HULL, 8, c, s)
    fb.poly(CX, CY, _h, HULL, True)
    _rotate(_p, _SPOTS, 5, c, s)
    fb.ellipse(CX + _p[0], CY + _p[1], 3, 2, CANOPY, True)
    hot = int(t * 24) % 2
    for i in (2, 4):                                   # engines
        x, y = CX + _p[i], CY + _p[i + 1]
        fb.ellipse(x, y, 4, 4, JET_HALO if hot else NOZZLE, True)
        fb.ellipse(x, y, 3, 3, NOZZLE, True)
        fb.ellipse(x, y, 2, 2, JET_HOT if hot else JET, True)
    fb.fill_rect(CX + _p[6] - 2, CY + _p[7] - 2, 4, 4, TIP_L)
    fb.fill_rect(CX + _p[8] - 2, CY + _p[9] - 2, 4, 4, TIP_R)


def _rot(dst, pts, c, s):
    for i, (u, v) in enumerate(pts):
        dst[2 * i] = int(u * c - v * s)
        dst[2 * i + 1] = int(u * s + v * c)
