"""MysteryChain v8 concept cases for the carrier PCB (pcb/, 1.6 mm). Two variants for review, not final.

A  "cable cove": classic 1.2 wall around the boards, a 12.75 x 6.9 cove at the USB-C so any cable head
   (USB-IF max 12.35 x 6.5) reaches the receptacle face. 4 perimeter snap hooks.
B  "boards in the wall": wall only 0.8 outside the board edges (the carrier sits in a channel: housing
   ledge in front, cover rim behind), flush port. 2 perimeter snap hooks.

Both: USB-C swapped for the long HX TYPE-C 16P L10.0 (LCSC C41427495, same pads, +2.65 mm), display header
pins cut flush behind the carrier, 402030 in a 0.6-floor pocket of the back cover (no tape), motor in the lug
beyond the tongue tip, display held at the round end by two snap bumps in the housing (pushed past on insertion).

Retention (nothing floats): crush ribs (0.1 interference) centre the display board and hold the motor; the
carrier follows the display through the soldered header. Four rigid posts on the solid cover plate (no slots: the
back face has no openings) press the stack onto the bezel ledge with POST_IN contact; the solid rim stays 0.1 short
as a backstop and the hook grooves have no axial play, so the cover sits flush. The battery slides into rails with 0.35 lips.

Cover fitting (no lug hooks): two tabs at the cover's lug-end corners, beside the keyring slot, outside the battery
path. Assembly: electronics in, battery into the cover rails, tabs into the sockets in the lug end wall, swing the
cover down, the round-end hooks snap.

Coordinates as v7: origin = display centre, z = 0 back face, +Y lug, -Y USB-C, +X right seen from the front.
Usage: python case_v8.py A|B   -> out/v8<a|b>.step (assembly) + out/v8<a|b>_<part>.stl
                                  + print/v8<a|b>_<part>.stl (printed parts only, on the bed: housing front down)
"""
import math
import struct
import sys
from collections import defaultdict
from itertools import permutations
from pathlib import Path

from build123d import (Align, Axis, Box, Circle, Color, Compound, Cone, Cylinder, Kind, Location, Plane, Polygon, Pos,
                       Rectangle, RectangleRounded, Rot, SlotOverall, export_step, export_stl, extrude, offset,
                       revolve)

V = (sys.argv[1] if len(sys.argv) > 1 else "A").upper()
OUT = Path(__file__).parent / "out"
MIN = (Align.CENTER, Align.CENTER, Align.MIN)

# ---------------------------------------------------------------- boards (pcb/ Gerbers + STEP, board 1.6)
DISP_R, TAB_HX, TAB_TOP = 19.05, 11.43, 26.45          # display module PCB, centred at the origin
CARR_CY, CARR_R, TONGUE_HX, TONGUE_TOP = 0.5, 19.43, 11.555, 26.54
LCD_D, LCD_DY, LCD_STACK, WIN_D, GLASS_D = 35.6, -0.335, 1.626, 34.6, 35.2
BEZEL, GLASS_GAP, PCB_T, HEADER_GAP = 0.4, 0.15, 1.6, 2.52
H = 13.74
D_DF = BEZEL + GLASS_GAP + LCD_STACK      # display PCB front, depth from the front face
D_DB = D_DF + PCB_T
D_CF = D_DB + HEADER_GAP                   # carrier front
D_CB = D_CF + PCB_T                        # carrier back (7.90)


def z(d):
    return H - d


Z_CB, Z_CF, Z_DB, Z_DF = z(D_CB), z(D_CF), z(D_DB), z(D_DF)

# XIAO flat on the carrier back (0.25 pads), stock USB-C replaced by HX TYPE-C 16P L10.0
XIAO_HX, XIAO_Y = 8.89, (-15.30, 5.65)
Z_XIAO_C = Z_CB - 0.25 - 1.0
USB_W, USB_T, USB_L, USB_FACE = 8.64, 3.26, 10.0, -16.83 - 2.65
Z_USB = Z_XIAO_C - USB_T / 2
OVERMOLD = (12.35, 6.5)                    # USB-IF max plug overmold
COVER_T = 1.0

BAT = (20.0, 30.0, 4.0)                    # 402030
FLOOR = 0.6                                # cover under the battery
BAT_Y0 = XIAO_Y[1] + 0.2 + 1.2             # leads toward the XIAO, bent back to the pads at y 11.43
BAT_GAP = 0.3
MOTOR_D, MOTOR_T = 10.0, 3.0

CLR, FIT = 0.2, 0.1                        # board edge <-> wall, cover <-> wall
WALL = {"A": 1.2, "B": 0.8}[V]
CATCH = {"A": 0.35, "B": 0.25}[V]          # hook undercut = groove depth in the wall
CY = 0.44                                  # body circle centre: equalises display (bottom) and carrier (sides)
HOOK_ANGLES = {"A": (40, 140, 220, 320), "B": (220, 320)}[V]

# front parts on the carrier (case coords from the PCB STEP): x0, x1, y0, y1, height
FRONT_PARTS = [(7.76, 9.76, -5.96, -4.71, 1.45), (5.73, 6.98, -1.38, 0.62, 1.45), (8.65, 9.90, -1.51, 0.49, 1.45),
               (2.76, 4.36, -1.86, 0.83, 1.35), (-1.45, 1.45, -1.54, 1.28, 1.25), (-0.98, 0.72, -3.12, -2.22, 0.55),
               (-7.48, -5.48, 14.48, 15.73, 1.45), (-7.48, -5.48, 17.40, 18.65, 1.40), (-7.60, -4.60, 19.78, 22.88, 1.25),
               (-9.08, -8.18, 20.48, 22.18, 0.55)]
BACK_PARTS = [(9.11, 10.71, 11.03, 11.83, 0.87), (3.01, 4.61, 13.82, 14.62, 0.87)]   # C8, C5


# ---------------------------------------------------------------- helpers
def zbox(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def zcyl(x, y, r, z0, z1):
    return Pos(x, y, z0) * Cylinder(r, z1 - z0, align=MIN)


def slab(face, z0, z1):
    return Pos(0, 0, z0) * extrude(face, z1 - z0)


def disp_outline(g):
    return Circle(DISP_R + g) + Pos(0, (TAB_TOP + g) / 2) * Rectangle(2 * (TAB_HX + g), TAB_TOP + g)


def carr_outline(g):
    return (Pos(0, CARR_CY) * Circle(CARR_R + g)
            + Pos(0, (TONGUE_TOP + g + CARR_CY) / 2) * Rectangle(2 * (TONGUE_HX + g), TONGUE_TOP + g - CARR_CY))


def ray(cx, cy, r, phi):
    """Distance from the body centre (0, CY) along angle phi to the circle (cx, cy, r)."""
    ux, uy = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = -cx, CY - cy
    b = ux * dx + uy * dy
    return -b + math.sqrt(b * b - (dx * dx + dy * dy - r * r))


def bore_r(phi):
    return max(ray(0, 0, DISP_R, phi), ray(0, CARR_CY, CARR_R, phi)) + CLR


def sector(c, r0, r1, deg0, deg1, z0, z1):
    """Annular sector around centre c (x, y)."""
    pts = [(r1 * math.cos(math.radians(a)), r1 * math.sin(math.radians(a))) for a in _steps(deg0, deg1)]
    pts += [(r0 * math.cos(math.radians(a)), r0 * math.sin(math.radians(a))) for a in _steps(deg1, deg0)]
    return Pos(c[0], c[1], z0) * extrude(Polygon(*pts, align=None), z1 - z0)


def _steps(a0, a1, n=24):
    return [a0 + (a1 - a0) * i / n for i in range(n + 1)]


# ---------------------------------------------------------------- envelope
def r_out():
    """Smallest body radius that leaves WALL outside every board edge point (lug strip covers the tab/tongue)."""
    lug_hw, r = TONGUE_HX + CLR + WALL, 0.0
    for c, rad, hx in (((0, 0), DISP_R, TAB_HX), ((0, CARR_CY), CARR_R, TONGUE_HX)):
        for i in range(1440):
            a = 2 * math.pi * i / 1440
            x, y = c[0] + rad * math.cos(a), c[1] + rad * math.sin(a)
            if abs(x) < hx and y > 0:
                continue                   # tab / tongue edge, inside the lug
            if y >= CY and lug_hw - abs(x) >= CLR + WALL:
                continue
            r = max(r, math.hypot(x, y - CY) + CLR + WALL)
    return round(r + 0.005, 2)


R_OUT = r_out()
LUG_HW = TONGUE_HX + CLR + WALL
CAV_END = BAT_Y0 + BAT[1] + BAT_GAP
LUG_CAV_HW = 11.2                          # beyond the tongue tip: battery + rails + cover tabs
KEY_WEB, KEY_SLOT_W, KEY_SLOT_L, KEY_BAR = 1.0, 3.0, 10.0, 2.2
KEY_CY = CAV_END + KEY_WEB + KEY_SLOT_W / 2
LUG_TOP = CAV_END + KEY_WEB + KEY_SLOT_W + KEY_BAR
MOTOR_Y = TONGUE_TOP + CLR + 0.25 + MOTOR_D / 2 + 0.25
Y_BOTTOM = CY - R_OUT
USB_RECESS = USB_FACE - Y_BOTTOM
Z_BTN = (COVER_T + Z_CB) / 2

# snap hooks (cover -> housing). Arm 0.7 thick; root relieved 0.5 into the cover so the free length is ~3.8.
HOOK_W, HOOK_T = 5.0, 0.7
CATCH_Z1 = Z_CB - 0.3                      # arm tip stays below the carrier
CATCH_Z0 = CATCH_Z1 - 0.8 - 0.5            # retention face (45 deg), 0.5 flat, 0.8 lead-in
# groove floor meets the catch face at nominal (<= 0.04 play), else the posts push the cover out by the play
GROOVE = (CATCH_Z0 - CATCH + 0.2 * CATCH / (0.2 + CATCH) - 0.02, CATCH_Z1 - 0.1)
# cover tabs: x span (outside the battery path), z span (housing lip below = TAB_Z[0]), reach into the end wall
TAB_X, TAB_Z, TAB_L = (BAT[0] / 2 + 0.15, LUG_CAV_HW - FIT), (0.6, 2.0), 1.0

# retention
RIB_IN = 0.1                                # crush-rib interference on the display edge and the motor
RIM_GAP = 0.1                               # solid cover rim stops short of the carrier back (backstop only)
POST_IN = 0.05                              # post tip past the carrier back face (tune after a test print)
SNAP_IN, SNAP_W, SNAP_ANG = 0.2, 6.0, (235, 305)   # snap bump: overlap on the display edge (tune after a test print),
                                                  # arc length, angles
POST_R = 15.8                               # post radius about the carrier centre
POSTS = [(30, 1), (150, -1), (205, 1), (335, -1)]              # angle, tangential side (+-1.6 off the radial)
BAT_LIP_Z = FLOOR + BAT[2] + 0.15


# ---------------------------------------------------------------- front housing
def lcd_pocket_profile():
    """v7: LCD recess (wider on the tab half) + LCD neck/FPC bend pocket, inner corners rounded."""
    r = LCD_D / 2 + 0.2
    prof = (Pos(0, LCD_DY) * Circle(r)
            + (Pos(0, LCD_DY) * Circle(r + 0.5) & Pos(0, LCD_DY + 10) * Rectangle(40, 20))
            + offset(Polygon((-8.85, 14.5), (8.85, 14.5), (8.85, 15.3), (6.95, 19.97), (6.95, 21.2),
                             (-6.95, 21.2), (-6.95, 19.97), (-8.85, 15.3), align=None), 1.0, kind=Kind.INTERSECTION))
    return offset(offset(prof, 1.0), -1.0)


def body_outline():
    return Pos(0, CY) * Circle(R_OUT) + Pos(0, (CY + LUG_TOP) / 2) * RectangleRounded(2 * LUG_HW, LUG_TOP - CY, 3.0)


def make_front_housing():
    body = extrude(body_outline(), H)
    try:   # soft outer edges: 0.8 on the front, 0.3 on the back (thin wall in B)
        body = body.fillet(0.8, body.edges().group_by()[-1]).fillet(0.3, body.edges().group_by()[0])
    except Exception as e:  # shortcut: fillet is cosmetic, keep the sharp body if OCC refuses
        print("fillet skipped:", e)
    under = disp_outline(CLR) + carr_outline(CLR)
    cuts = [
        zcyl(0, LCD_DY, WIN_D / 2, z(BEZEL) - 0.1, H + 1),
        Pos(0, LCD_DY, H - 0.2) * Cone(WIN_D / 2, WIN_D / 2 + 0.3, 0.3, align=MIN),
        slab(lcd_pocket_profile(), Z_DF, z(BEZEL)),
        zbox(-8.92, 8.92, 23.96, TAB_TOP + CLR, Z_DF - 0.1, Z_DF + 1.164 + 0.3),   # header front solder joints
        slab(disp_outline(CLR), Z_CF - 0.01, Z_DF),          # display PCB + header gap
        slab(under, -1, Z_CF),                                # carrier channel + insertion path
        zbox(-LUG_CAV_HW, LUG_CAV_HW, TONGUE_TOP, CAV_END, -1, Z_CB),              # battery beyond the tongue
        zcyl(0, MOTOR_Y, MOTOR_D / 2 + 0.25, Z_CB - 0.1, Z_CB + MOTOR_T + 0.2),     # motor, from the back
        Pos(0, KEY_CY, -1) * extrude(RectangleRounded(KEY_SLOT_L, KEY_SLOT_W, KEY_SLOT_W / 2 - 0.05), H + 2),
        # button (-X) and slide switch (+X) openings, behind the carrier
        Pos(-R_OUT - 1, CY, Z_BTN) * Rot(0, 90, 0) * extrude(RectangleRounded(2.2, 3.6, 0.6), 4),
        Pos(R_OUT + 1, CY, Z_BTN) * Rot(0, -90, 0) * extrude(RectangleRounded(1.6, 3.4, 0.5), 4),
        Pos(0, CY) * sector((0, 0), R_OUT - WALL - 1, R_OUT - 0.45, 227.5, 232.5, -1, 0.7),   # pry notch
    ]
    if V == "A":   # cable cove: overmold max + 0.2/side, open to the back, floor = receptacle face
        hw, top = OVERMOLD[0] / 2 + 0.2, Z_USB + OVERMOLD[1] / 2 + 0.2
        prof = Plane.XZ * Pos(0, (top - 1) / 2) * RectangleRounded(2 * hw, top + 1, 1.5)
        cuts += [Pos(0, -17.5, 0) * extrude(prof, 12)]
    else:          # port hole + 0.3 lead-in step
        cuts += [Pos(0, -14, Z_USB) * extrude(Plane.XZ * SlotOverall(USB_W + 0.7, USB_T + 0.7), 10),
                 Pos(0, Y_BOTTOM + 0.3, Z_USB) * extrude(Plane.XZ * SlotOverall(USB_W + 1.3, USB_T + 1.3), 2)]
    for a in HOOK_ANGLES:   # grooves: annular sectors, depth = CATCH beyond the local bore
        rb = bore_r(a)
        half = math.degrees((HOOK_W / 2 + 0.4) / rb)
        cuts.append(Pos(0, CY) * sector((0, 0), rb - 1.0, rb + CATCH + 0.05, a - half, a + half, *GROOVE))
    for s in (-1, 1):       # cover tab sockets: floor = tab back (no play), 0.3 headroom to swing the cover in
        cuts.append(zbox(s * (TAB_X[0] - 0.15), s * (TAB_X[1] + 0.05), CAV_END - 0.1, CAV_END + TAB_L + 0.15,
                         TAB_Z[0], TAB_Z[1] + 0.3))
    ribs = [crush_rib(*[(DISP_R + CLR) * f(math.radians(a)) for f in (math.cos, math.sin)], a, CLR + RIB_IN,
                      Z_DB, Z_DF) for a in (210, 330)]
    ribs += [crush_rib(x, TAB_TOP + CLR, None, CLR + RIB_IN, Z_DB, Z_DF) for x in (-10, 10)]   # tab top
    rm = MOTOR_D / 2 + 0.25
    ribs += [crush_rib(rm * math.cos(math.radians(a)), MOTOR_Y + rm * math.sin(math.radians(a)), a, 0.25 + RIB_IN,
                       Z_CB - 0.1, Z_CB + MOTOR_T + 0.2) for a in (90, 210, 330)]
    snaps = [Rot(0, 0, a) * _snap() for a in SNAP_ANG]
    return body.cut(*cuts).fuse(*ribs, *snaps).clean()


def _snap():
    """Bump on the round-end bore (built at angle 0) filling the board gap: a long ramp from the carrier front (gentle
    push-in, no carrier contact: its edge is inside the display's here), flat retention face 0.05 below the display
    back, SNAP_IN over the display edge. The soldered stack is pushed past it."""
    rb, ri, top = DISP_R + CLR, DISP_R - SNAP_IN, Z_DB - 0.05
    prof = Plane.XZ * Polygon((rb + 0.5, Z_CF + 0.05), (rb, Z_CF + 0.05), (ri, top - 0.3), (ri, top), (rb + 0.5, top),
                              align=None)
    deg = math.degrees(SNAP_W / ri)
    return Rot(0, 0, -deg / 2) * revolve(prof, Axis.Z, deg)


def crush_rib(x, y, a, protrude, z0, z1):
    """Vertical half-round rib on a wall point (x, y) facing a cavity centre at angle a (None: wall faces -Y),
    tip `protrude` off the wall, 0.5 lead-in cone at z0 (the side the part comes in from)."""
    rr = 0.5
    nx, ny = (0.0, -1.0) if a is None else (-math.cos(math.radians(a)), -math.sin(math.radians(a)))
    cx, cy = x - nx * (rr - protrude), y - ny * (rr - protrude)
    return (Pos(cx, cy, z0) * Cone(rr - protrude, rr, 0.5, align=MIN)).fuse(zcyl(cx, cy, rr, z0 + 0.5, z1))


# ---------------------------------------------------------------- back cover (battery pocket, clamp rim, hooks)
def make_back_cover():
    plate = (offset(disp_outline(CLR) + carr_outline(CLR), -FIT, kind=Kind.INTERSECTION)
             + Pos(0, (TONGUE_TOP + CAV_END - FIT) / 2) * Rectangle(2 * (LUG_CAV_HW - FIT), CAV_END - FIT - TONGUE_TOP))
    cover = extrude(plate, COVER_T)
    # clamp rim on the carrier back, around the carrier centre, with gaps for USB, button, switch, wire pads, battery
    rim_r = (18.5, CARR_R - 0.05)
    blocked = [(250, 290), (166, 194), (346, 374), (15, 37), (50, 130)] + [(a - 6, a + 6) for a in HOOK_ANGLES]
    free = [not any(g0 <= d < g1 or g0 <= d + 360 < g1 for g0, g1 in blocked) for d in range(360)]
    arcs, d = [], 0
    while d < 360:
        if free[d]:
            e = d
            while e < 360 and free[e]:
                e += 1
            arcs.append((d, e))
            d = e
        d += 1
    rims = [sector((0, CARR_CY), *rim_r, a0, a1, COVER_T - 0.1, Z_CB - RIM_GAP) for a0, a1 in arcs if a1 - a0 > 3]
    rims += [zbox(s * 10.45, s * 11.35, 17.0, TONGUE_TOP - 0.3, COVER_T - 0.1, Z_CB - RIM_GAP) for s in (-1, 1)]
    hooks = []
    for a in HOOK_ANGLES:
        rb = bore_r(a)
        # catch face trimmed to an arc: a flat catch's corners would rub 0.1 into the curved groove
        hooks.append(Pos(0, CY) * Rot(0, 0, a) * (_hook(rb - FIT - 0.1) & Cylinder(rb + CATCH, 20, align=MIN)))
    hooks += [zbox(s * TAB_X[0], s * TAB_X[1], CAV_END - FIT - 1.0, CAV_END + TAB_L, *TAB_Z) for s in (-1, 1)]
    cover = cover.fuse(*rims, *hooks)
    cuts = [zbox(-BAT[0] / 2 - BAT_GAP, BAT[0] / 2 + BAT_GAP, BAT_Y0 - BAT_GAP, CAV_END, FLOOR, COVER_T + 1)]
    for a in HOOK_ANGLES:   # root relief: slot beside each arm so it flexes from the cover's back face
        rb = bore_r(a)
        cuts.append(Pos(0, CY) * Rot(0, 0, a) * Pos(rb - FIT - 0.1 - HOOK_T - 0.25, 0, 0.5)
                    * Box(0.5, HOOK_W, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    # battery rails with 0.35 lips (slide in from the lug end), run to the cover end, notched for C8
    y0, y1, bx = BAT_Y0 + 1.0, CAV_END - FIT, BAT[0] / 2
    rails = [zbox(s * (bx + 0.15), s * (bx + 0.75), y0, y1, FLOOR, BAT_LIP_Z + 0.4).fuse(
             zbox(s * (bx - 0.35), s * (bx + 0.15), y0, y1, BAT_LIP_Z, BAT_LIP_Z + 0.4)) for s in (-1, 1)]
    rails[1] = rails[1].cut(zbox(8.9, 10.9, 10.7, 12.15, BAT_LIP_Z + 0.1, Z_CB))
    return cover.cut(*cuts).fuse(*[_post(a, s) for a, s in POSTS], *rails).clean()


def _post(a, s):
    """Rigid post on the cover plate, Ø1.6 with a 0.4 cone to a Ø0.8 tip, POST_IN past the carrier back."""
    tip_z = Z_CB + POST_IN
    return Pos(0, CARR_CY) * Rot(0, 0, a) * Pos(POST_R, s * 1.6, 0) * zcyl(0, 0, 0.8, COVER_T - 0.01, tip_z - 0.4).fuse(
        Pos(0, 0, tip_z - 0.4) * Cone(0.8, 0.4, 0.4, align=MIN))


def _hook(r_face):
    """Arm + catch at +X: outer face at r_face, catch CATCH beyond the wall line, built at angle 0."""
    arm = Pos(r_face - HOOK_T / 2, 0, (COVER_T - 0.1 + CATCH_Z1) / 2) * Box(HOOK_T, HOOK_W, CATCH_Z1 - COVER_T + 0.1)
    rw = r_face + FIT + 0.1
    prof = Plane.XZ * Polygon((r_face - 0.05, CATCH_Z0 - CATCH), (rw + CATCH, CATCH_Z0),
                              (rw + CATCH, CATCH_Z0 + 0.5), (r_face - 0.05, CATCH_Z1), align=None)
    return arm.fuse(extrude(prof, amount=HOOK_W / 2, both=True))


# ---------------------------------------------------------------- mesh repair
def repair_stl(path):
    """The OCC mesher can use one chord as a diagonal on both faces that meet along a curve (4 triangles on one edge):
    flip that diagonal on one of them, then assert the binary STL is manifold. No vertex moves."""
    data = bytearray(Path(path).read_bytes())
    n = struct.unpack_from("<I", data, 80)[0]
    tris = [[struct.unpack_from("<3f", data, 96 + 50 * i + 12 * k) for k in range(3)] for i in range(n)]

    def key(p):
        return tuple(round(c, 4) for c in p)

    def normal(a, b, c):
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        w = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.hypot(*w) or 1.0
        return tuple(x / length for x in w)

    def edge_map():
        edges = defaultdict(list)                    # edge -> (triangle, start, end, third vertex)
        for i, t in enumerate(tris):
            for k in range(3):
                a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                edges[frozenset((key(a), key(b)))].append((i, a, b, c))
        return edges

    for e in [e for e, uses in edge_map().items() if len(uses) == 4]:
        edges = edge_map()
        for (i, a, b, c), (j, a2, _, d) in permutations(edges[e], 2):
            if (key(a2) != key(a) and frozenset((key(c), key(d))) not in edges          # opposite direction, free diagonal
                    and sum(x * y for x, y in zip(normal(*tris[i]), normal(*tris[j]))) > 0):    # same face
                for t, new in ((i, [a, d, c]), (j, [d, b, c])):
                    tris[t] = new
                    struct.pack_into("<12f", data, 84 + 50 * t, *normal(*new), *new[0], *new[1], *new[2])
                break
    bad = sum(len(uses) != 2 for uses in edge_map().values())
    assert not bad, f"{path}: {bad} non-manifold edges"
    Path(path).write_bytes(data)


# ---------------------------------------------------------------- electronics (envelopes, no vendor STEP: RAM)
def electronics():
    p = {}
    p["display_pcb"] = slab(disp_outline(0), Z_DB, Z_DF)
    p["lcd_glass"] = zcyl(0, LCD_DY, GLASS_D / 2, Z_DF, Z_DF + LCD_STACK)
    p["carrier_pcb"] = slab(carr_outline(0), Z_CB, Z_CF)
    p["header"] = zbox(-8.89, 8.89, 23.8, 26.2, Z_CF, Z_DB)
    p["front_parts"] = Compound([zbox(x0, x1, y0, y1, Z_CF, Z_CF + h) for x0, x1, y0, y1, h in FRONT_PARTS])
    p["back_parts"] = Compound([zbox(x0, x1, y0, y1, Z_CB - h, Z_CB) for x0, x1, y0, y1, h in BACK_PARTS]
                               + [zbox(x - 0.4, x + 0.4, 25.01 - 0.4, 25.01 + 0.4, Z_CB - 0.5, Z_CB)
                                  for x in (-7.62, -5.08, -2.54, 0, 2.54, 5.08, 7.62)])      # cut pin stubs
    p["xiao"] = (Pos(0, sum(XIAO_Y) / 2, Z_XIAO_C) * extrude(RectangleRounded(2 * XIAO_HX, XIAO_Y[1] - XIAO_Y[0], 1.905), 1.0)
                 ).fuse(zbox(-7.4, 7.4, -13.5, 3.5, Z_XIAO_C - 2.0, Z_XIAO_C))
    p["usb_c_L10"] = Pos(0, USB_FACE + USB_L, Z_USB) * extrude(Plane.XZ * SlotOverall(USB_W, USB_T), USB_L)
    p["battery_402030"] = zbox(-BAT[0] / 2, BAT[0] / 2, BAT_Y0, BAT_Y0 + BAT[1], FLOOR, FLOOR + BAT[2])
    p["motor"] = zcyl(0, MOTOR_Y, MOTOR_D / 2, Z_CB, Z_CB + MOTOR_T)
    xb = bore_r(180) - 0.1
    p["button_env"] = zbox(-xb + 0.6, -xb + 4.1, CY - 3, CY + 3, Z_BTN - 1.75, Z_BTN + 1.75).fuse(
        zbox(-(R_OUT - 0.3), -xb + 0.7, CY - 1.4, CY + 1.4, Z_BTN - 0.75, Z_BTN + 0.75))
    xs = bore_r(0) - 0.1
    p["switch_env"] = zbox(xs - 4.6, xs - 1.0, CY - 4.3, CY + 4.3, Z_BTN - 1.6, Z_BTN + 1.6).fuse(
        zbox(xs - 1.1, R_OUT - 0.3, CY - 0.75, CY + 0.75, Z_BTN - 0.5, Z_BTN + 0.5))
    return p


COLORS = {"front_housing": (0.93, 0.92, 0.89, 0.55), "back_cover": (0.48, 0.55, 0.60, 1),
          "display_pcb": (0.12, 0.37, 0.66, 1), "lcd_glass": (0.05, 0.05, 0.05, 1), "carrier_pcb": (0.1, 0.45, 0.2, 1),
          "header": (0.1, 0.1, 0.1, 1), "front_parts": (0.6, 0.5, 0.3, 1), "back_parts": (0.85, 0.7, 0.2, 1),
          "xiao": (0.3, 0.3, 0.35, 1), "usb_c_L10": (0.75, 0.75, 0.78, 1), "battery_402030": (0.79, 0.64, 0.15, 1),
          "motor": (0.7, 0.7, 0.7, 1), "button_env": (0.2, 0.2, 0.2, 1), "switch_env": (0.2, 0.2, 0.2, 1)}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    printed = {"front_housing": make_front_housing(), "back_cover": make_back_cover()}
    elec = electronics()
    parts = {**printed, **elec}
    kids = []
    for name, shp in parts.items():
        shp.label, shp.color = name, Color(*COLORS[name])
        kids.append(shp)
    tag = f"v8{V.lower()}"
    export_step(Compound(children=kids, label=tag), str(OUT / f"{tag}.step"))
    for name, shp in parts.items():
        export_stl(shp, str(OUT / f"{tag}_{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
    PRINT = OUT.parent / "print"
    PRINT.mkdir(exist_ok=True)
    for name, shp in printed.items():      # housing flipped onto its front face, then every part dropped to z = 0
        bed = Rot(180, 0, 0) * shp if name == "front_housing" else shp
        bed = Pos(0, 0, -bed.bounding_box().min.Z) * bed
        export_stl(bed, str(PRINT / f"{tag}_{name}.stl"), tolerance=0.02, angular_tolerance=0.2)
        repair_stl(PRINT / f"{tag}_{name}.stl")
    # interference check: printed parts vs everything else
    bad, pre = [], []
    expected = {("front_housing", "display_pcb"), ("front_housing", "motor"), ("back_cover", "carrier_pcb")}
    names = list(parts)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a not in printed and b not in printed:
                continue
            r = parts[a] & parts[b]
            v = r.volume if r else 0.0
            if v > 0.01:
                (pre if (a, b) in expected else bad).append(f"{a} x {b}: {v:.2f} mm3")
    print(f"{tag}: D {2 * R_OUT:.2f}  H {H:.2f}  L {LUG_TOP - Y_BOTTOM:.2f}  lug {2 * LUG_HW:.2f}  "
          f"wall {WALL}  USB face {USB_RECESS:+.2f} inside  battery y {BAT_Y0:.2f}..{BAT_Y0 + BAT[1]:.2f}  "
          f"motor y {MOTOR_Y:.2f}  swell back {Z_CB - 0.97 - FLOOR - BAT[2]:.2f}")
    for k, s in printed.items():
        bb = s.bounding_box()
        print(f"  {k}: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f}  vol {s.volume:.0f} mm3")
    print("interference:", "none" if not bad else "\n  " + "\n  ".join(bad))
    snap = sum((Rot(0, 0, a) * _snap() & Pos(0, 0, -0.3) * parts["display_pcb"]).volume for a in SNAP_ANG)
    assert snap > 0.05, f"snap bumps do not catch the display ({snap:.2f} mm3)"
    print(f"snap bumps: display 0.3 back would overlap {snap:.2f} mm3 (it is caught)")
    print("designed preload overlaps (ribs / posts):", "; ".join(pre) or "none")
