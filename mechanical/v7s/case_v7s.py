"""MysteryChain - v7s TEST: v7.6 (separate modules, no carrier PCB) with a screwed back cover.

Changes vs ../pet_case.step.py: body bore +2 mm diameter (INNER_GROW), wall 1.8 -> 2.2, all snap hooks / grooves /
pry notch removed. No midframe: the back cover is a 3.0 plate inside the housing walls (ears reach the outside only
at the screws) and carries the old deck features (pin rails, XIAO pad + stop rib, button backer, switch stops, battery
ribs, display clamp posts). Held by 4 M2 socket-head (hex key) screws in straight counterbores: 2 in the lug end beside
the keyring slot, 2 in outer bosses at 230/310 deg. The cover front is the old deck front, so every internal z is unchanged.
Usage: python case_v7s.py  -> print/*.stl in print orientation + interference check.

(v7 notes below.)

Coordinates: origin = display center, back face z=0, front (display) face z=H, +Z toward the viewer.
Looking at the display: +X right, +Y up (display tab + keyring lug at the top).
Depths "d" are measured inward from the front face (mm); z = H - d.

Layers (front to back):
  bezel | display (LCD) | display PCB | rear component clearance + display wires (+ motor in the lug) |
  XIAO + button + passives  |  battery (beside the XIAO, under the tab, into the lug) | back cover

Assembly order (all from the back): display (tab into the lug pocket) -> motor (adhesive, ring on the lug skin) ->
button -> back cover (+XIAO, battery) -> 4 screws.

Load paths:
  - Display: back cover -> cover posts -> display PCB -> housing step (LCD floats).
  - USB insertion: the cable plug pushes the XIAO to +Y -> header pins + cover stop rib.
  - Button press: button body -> cover backer block (BTN_BACK behind it: fill the gap).
  - Keyring: slot + bridge at the lug end, one piece with the body (not through the cover / PCB).

Splash: round screen protector bonded on the flat front face over the window. The USB-C port sits in a
port-shaped hole in the wall (open); power on/off in firmware.
Battery switch (EG1390) lies on the cover, its actuator reached from the back through a slot in the
cover (tip 1.0 below the cover face); a piece of tape over the slot seals it.
"""

import math
from pathlib import Path

from build123d import (
    Align, Box, Circle, Compound, Cone, Cylinder, Kind, Location, Plane, Polygon, Pos, Rectangle, RectangleRounded,
    Rot, SlotOverall, export_stl, extrude, import_step, offset,
)

HERE = Path(__file__).resolve().parent
MIN = (Align.CENTER, Align.CENTER, Align.MIN)

# ---------------------------------------------------------------- dimensions (mm)
# GC9A01 1.28" round module (measured from the Teyleten Robot STEP)
DISP_STEP = HERE / "parts" / "gc9a01_teyleten_nopins.step"   # vendor STEP minus the 7-pin header
DISP_PCB_D = 38.1
MODULE_L = 45.5          # round PCB + rectangular tab, total length
TAB_W = 22.86
DISP_PCB_T = 1.6          # 1.5875 + mounting-hole pad rings (pads sit on the step)
LCD_D = 35.6             # LCD panel (with neck), offset LCD_DY from the PCB center
LCD_DY = -0.335
LCD_STACK = 1.626        # PCB front -> polarizer front (model: no tape)
GLASS_GAP = 0.15         # polarizer - lip gap: layer rounding of the lip/step faces (~±0.08) + tape spread
DISP_REAR = 3.25         # display PCB back -> XIAO = 3.0 net (XIAO STEP bottom protrusion 0.25); rear SOT-23 LDO <=1.45
WIN_D = 34.6             # window: active area Ø32.05 + black ring, lip covers the glass edge (Ø35.2) by 0.3
TAB_REAR = 2.5           # behind the tab pads: header removed, solder/pin stubs <=1 + 30AWG wires bent flat
SOLDER_HALF_X, SOLDER_Y, SOLDER_H = 8.52, (24.36, 26.14), 1.164   # front-side solder joints
NECK_GROW = 1.0          # extra on every side of the LCD neck/FPC pocket (PLA test print: 0.35 was too tight)
LCD_TOP_GROW = 0.5       # extra LCD recess radius on the tab half (PLA test print: header in the solder pocket pulls the glass toward the tab, 0.2 too tight)
LCD_CORNER_R = 1.0       # rounds the inner corners where the LCD recess meets the neck pocket / the tab-half step

# XIAO nRF52840 Sense (measured from the official Seeed STEP)
XIAO_STEP = HERE.parent / "parts" / "xiao_nrf52840_sense.step"
XIAO_PCB_CX, XIAO_PCB_CZ = 1.805, -6.11   # STEP-local PCB center (x, z)
XIAO_USB_FACE_X = 13.81                   # STEP-local USB-C front face
XIAO_TOP_Y = 4.21                         # STEP-local highest point (USB-C)
XIAO_SHIELD_Y = 3.0
XIAO_PCB_T = 1.0                          # STEP: PCB back z = origin - 1.0
XIAO_USB_CY = 2.605                       # USB-C shell height center below the origin (shell: PCB back -3.21..0)
XIAO_PCB_R = 1.905                        # PCB corner radius
# USB-C front face in the assembly (world Y): 0.9 behind the outer wall at x=0; the PCB corners reach into
# the hook groove radius (0.78 of wall left outside their pocket)
USB_FACE_Y = -21.6       # v7s: kept 0.9 behind the outer wall (RO 22.5), asserted below
USB_FIT = 0.35           # port-shaped hole around the USB-C shell (8.94 x 3.21), per side (PLA test print, thick nozzle: 0.2 too tight)
USB_HOLE = (8.94 + 2 * USB_FIT, 3.21 + 2 * USB_FIT)
# breakaway plug printed in the USB hole (no support): roof/floor gap = 1 layer height, side gap > half a nozzle width
PLUG_GAP_Z, PLUG_GAP_SIDE = 0.3, 0.5   # A1 test: 0.2 / 0.35 fused, plug would not break out
XIAO_FIT = 0.35          # wall pocket around the XIAO's USB end: the PCB corners must not be squeezed (was 0.25)
XIAO_RST_X, XIAO_RST_DY = -5.7, 3.4       # reset button (Seeed STEP): world X, distance from the USB-C face
# header pins (spacer removed, cut short) stuck into the cover pin rails: they carry the USB-C plug force
XIAO_PIN_X, XIAO_PIN_Y0, XIAO_PIN_N = 7.62, USB_FACE_Y + 4.45, 7   # world, rows at +-X, pitch 2.54 toward +Y
PIN_HOLE_D = 1.2         # ~0.55 square pin (diag 0.78). PLA test print: Ø0.9 printed too small, pins didn't go in at all.
PIN_RAIL_X = (6.75, 9.3)  # inner edge clears the reset hole + a part near the USB end; outer < passives (9.5)
PIN_RAIL_GAP = 0.5       # rail top <-> XIAO PCB back: room for the pins' solder fillets

MOTOR_D, MOTOR_T = 10.0, 3.0
MOTOR_WIRE_SIDE = 1      # ring wire gap: +1 = +X (right, seen from the front), -1 = -X

SW_ACT_W, SW_TRAVEL = 1.5, 1.5
# battery switch: EG1390 (desoldered from the LilyPad board), lying flat on the cover, actuator -Z
SW_BODY = (3.5, 7.0, 1.5)             # x, y (slide direction), z; 7.0 measured
SW_ACT_L, SW_ACT_T = 2.0, 1.0         # actuator: protrusion, thickness (its width along Y = SW_ACT_W)
SW_X, SW_Y = -11.25, -7.0             # body center: beside the XIAO's D0-D6 edge, clear of leg 205 / hook 230
# 6x6x5 tact button (THT), plunger -X through the wall, legs +X (cut short / wires)
BTN_BODY = (3.5, 6.0, 6.0)   # x (depth), y, z
BTN_PLUNGER = (1.5, 3.5)     # round stem: protrusion, diameter (total height 5.0)
BTN_HOLE_D = 4.1             # wall hole: stem + 0.3 per side
BTN_DIMPLE_D = 6.4           # finger dimple (and printed cap seat)
BTN_REVEAL = 0.3             # stem tip past the dimple floor
BTN_BACK = 4.0           # backer block moved this far away from the button (toward +X)

# LiPo 402030 (~200 mAh) - chosen, not bought yet
BAT_W, BAT_L, BAT_T = 20.0, 30.0, 4.0
BAT_SWELL = 0.5            # swelling allowance (~10% of thickness)
BAT_GAP = 0.5              # side clearance
BAT_SINK = 1.0             # battery pocket depth into the back cover (3.0 plate -> 2.0 floor)
BAT_WIRE = 1.5             # lead bend at the XIAO end

# case
FIT = 0.25                 # display PCB - case radial clearance
CASE_FIT = 0.1             # back cover - housing wall, per side (was 0.2: parts sat loose)
WALL = 2.2                 # v7s (v7: 1.8)
INNER_GROW = 1.0           # v7s: bore radius +1 (diameter +2); the LCD recess + tab pocket still centre the display
BEZEL_T = 0.4              # front lip (3 layers, printed on the bed)
DECK_T = 1.0               # old midframe deck: only sets how deep the blind pin holes go into the cover
COVER_T = 3.0              # v7s: screwed plate inside the bore (ears out to the screws), carries the old midframe features
POST_R = 1.4               # display clamp posts on the cover
KEY_WEB, KEY_SLOT_W, KEY_SLOT_L, KEY_BAR = 1.2, 3.0, 10.0, 2.4   # tab pocket | slot | bridge
LEG_SHORT = 1.5            # display clamp legs end this far behind the PCB (PLA test print: too long). Fill with tape.

# ---------------------------------------------------------------- derived
RI = DISP_PCB_D / 2 + FIT + INNER_GROW
RO = RI + WALL
assert abs(USB_FACE_Y - (0.9 - RO)) < 1e-9
D_PCB_FRONT = BEZEL_T + GLASS_GAP + LCD_STACK          # display PCB sits on the case step
D_PCB_BACK = D_PCB_FRONT + DISP_PCB_T
D_XIAO_BOT = D_PCB_BACK + DISP_REAR
D_DECK_FRONT = D_XIAO_BOT + XIAO_TOP_Y + 0.3
D_COVER_FRONT = D_DECK_FRONT    # cover front = old deck front: set by the XIAO + USB-C, not the battery
H = D_COVER_FRONT + COVER_T
# battery lies on the deck; its swell must stay clear of the tab pads + wires
assert D_DECK_FRONT - BAT_T - BAT_SWELL >= D_PCB_BACK + TAB_REAR


def z(d):
    return H - d


# housing only: display stack this much further from the cover (more room behind the display); the cover is unchanged,
# its clamp posts now end LEG_SHORT + EXTRA_DEPTH behind the display PCB (fill with foam tape)
EXTRA_DEPTH = 7.0
HH = H + EXTRA_DEPTH            # housing height


def zd(d):
    """z of a display-relative depth in the housing (cover / XIAO / button z use z())."""
    return HH - d


Z_DF = z(D_DECK_FRONT)          # cover front face
assert abs(Z_DF - COVER_T) < 1e-9
Z_MID = Z_DF + 0.2 + BTN_BODY[2] / 2           # button height center: body 0.2 above the cover
assert Z_MID + BTN_BODY[2] / 2 <= z(D_PCB_BACK) - 1.5   # clear of the display PCB's rear parts (LDO <=1.45)
BTN_X_OUT = -(math.sqrt(RI**2 - (BTN_BODY[1] / 2) ** 2) - 0.05)   # body front face (corners on the bore)
TAB_HALF = TAB_W / 2 + FIT
TAB_TOP = MODULE_L - DISP_PCB_D / 2 + FIT

# XIAO placement: component side back (-Z), USB-C down (-Y)
XIAO_ORIGIN = (-XIAO_PCB_CZ, USB_FACE_Y + XIAO_USB_FACE_X, z(D_XIAO_BOT))
XIAO_PCB_TOP_Y = XIAO_ORIGIN[1] + 8.67     # antenna end (STEP-local x min = -8.67)
Z_USB = XIAO_ORIGIN[2] - XIAO_USB_CY

# battery: past the XIAO stop rib, long side up into the lug; the lug is full depth and ends behind it
# (fixed at the v7.3 spot: the XIAO moved 2.0 toward the USB wall in v7.4, battery + lug stay; the lead bend gains 2.0)
BAT_Y0 = 7.58
assert BAT_Y0 >= XIAO_PCB_TOP_Y + 1.3 + BAT_GAP + BAT_WIRE
LUG_IN_TOP = BAT_Y0 + BAT_L + BAT_GAP
KEY_SLOT_CY = LUG_IN_TOP + KEY_WEB + KEY_SLOT_W / 2
LUG_HALF, LUG_TOP = TAB_HALF + WALL, LUG_IN_TOP + KEY_WEB + KEY_SLOT_W + KEY_BAR
MOTOR_Y = (TAB_TOP + LUG_IN_TOP) / 2       # on the lug front skin, past the tab tip, in front of the battery

# M2 socket-head cap screws (ISO 4762: head Ø3.8 x 2.0), M2x8, cover -> housing: head flush in the cover, 7 in the pilot
PILOT_D, PILOT_DEPTH = 1.7, 7.5           # self-tapping into the print (tune: 1.6 tighter, 1.8 looser)
SCREW_D, HEAD_D, HEAD_H = 2.0, 3.8, 2.0
SCREW_CLR_D = 2.4                         # cover through hole
CB_D, CB_DEPTH = HEAD_D + 0.4, HEAD_H     # straight counterbore on the back face: head flush, 1.0 floor under it
SCREW_L = 8.0
CB_WALL = 0.8                             # min wall around the counterbore at the outer edge
BOSS_R = CB_D / 2 + CB_WALL               # outer boss radius around the round-side screws (was 3.25: counterbore broke out)
SCREW_RR = RI + PILOT_D / 2 + 1.2         # round-side screw radius: 1.2 wall to the bore

def polar(r, deg):
    a = math.radians(deg)
    return r * math.cos(a), r * math.sin(a)


# 230/310: clear of the button (180), USB-C (270), XIAO pocket; lug pair in the solid end beside the keyring slot
# lug pair pulled in from the end so the counterbore keeps CB_WALL to the lug end (was mid-solid: broke out at the corner)
SCREWS = [polar(SCREW_RR, a) for a in (230, 310)] + [(s * 9.5, LUG_TOP - BOSS_R) for s in (-1, 1)]
assert LUG_TOP - BOSS_R - PILOT_D / 2 - LUG_IN_TOP >= 1.2           # pilot wall to the lug cavity
assert 9.5 + BOSS_R <= LUG_HALF                                        # counterbore wall to the lug side
assert math.hypot(9.5 - (KEY_SLOT_L / 2 - KEY_SLOT_W / 2), LUG_TOP - BOSS_R - KEY_SLOT_CY) >= KEY_SLOT_W / 2 + BOSS_R


def body_outline():
    """Round body + lug + round-side screw bosses, inner corners closed with R1.5."""
    o = (Circle(RO) + Pos(0, LUG_TOP / 2) * RectangleRounded(2 * LUG_HALF, LUG_TOP, 3.0)
         + [Pos(*SCREWS[i]) * Circle(BOSS_R) for i in (0, 1)])
    return offset(offset(o, 1.5), -1.5)


def cover_pocket():
    """Cover outline (+CASE_FIT): bore + lug cavity, plus ears out to the outside only at the screws (lug end, bosses)."""
    o = (Circle(RI) + Pos(0, LUG_IN_TOP / 2) * Rectangle(2 * TAB_HALF, LUG_IN_TOP)
         + Pos(0, LUG_TOP) * Rectangle(2 * LUG_HALF + 2, 2 * (LUG_TOP - LUG_IN_TOP))
         + [Pos(*SCREWS[i]) * Circle(BOSS_R + 1.0) for i in (0, 1)])
    return offset(offset(o, 1.0), -1.0)   # round the inner corners where the ears meet the bore


def sector_box(r0, r1, width, z0, z1, deg):
    """Straight box, radial r0..r1, tangential width, z0..z1, at angle deg."""
    return Rot(0, 0, deg) * Pos((r0 + r1) / 2, 0, (z0 + z1) / 2) * Box(r1 - r0, width, z1 - z0)


def zbox(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def zcyl(x, y, r, z0, z1):
    return Pos(x, y, z0) * Cylinder(r, z1 - z0, align=MIN)


# ---------------------------------------------------------------- front housing
def lcd_pocket_profile():
    """LCD recess (wider on the tab half) + LCD neck/FPC bend pocket, inner corners rounded."""
    r = LCD_D / 2 + 0.2
    prof = (Pos(0, LCD_DY) * Circle(r)
            + (Pos(0, LCD_DY) * Circle(r + LCD_TOP_GROW) & Pos(0, LCD_DY + RO / 2) * Rectangle(2 * RO, RO))
            + offset(Polygon((-8.85, 14.5), (8.85, 14.5), (8.85, 15.3), (6.95, 19.97), (6.95, 21.2),
                             (-6.95, 21.2), (-6.95, 19.97), (-8.85, 15.3), align=None),
                     NECK_GROW, kind=Kind.INTERSECTION))
    return offset(offset(prof, LCD_CORNER_R), -LCD_CORNER_R)   # closing: fills only the inward corners


def make_front_housing():
    body = extrude(body_outline(), HH)

    cuts = [
        zcyl(0, LCD_DY, WIN_D / 2, zd(BEZEL_T) - 0.1, HH + 1),                  # window
        Pos(0, LCD_DY, HH - 0.2) * Cone(WIN_D / 2, WIN_D / 2 + 0.3, 0.3, align=MIN),  # window chamfer
        extrude(lcd_pocket_profile(), zd(BEZEL_T) - zd(D_PCB_FRONT)).moved(Location((0, 0, zd(D_PCB_FRONT)))),
        # header front-side solder joints
        zbox(-SOLDER_HALF_X - 0.4, SOLDER_HALF_X + 0.4, SOLDER_Y[0] - 0.4, SOLDER_Y[1] + 0.4,
             zd(D_PCB_FRONT) - 0.1, zd(D_PCB_FRONT) + SOLDER_H + 0.3),
        zcyl(0, 0, RI, -1, zd(D_PCB_FRONT)),                                  # main cavity
        Pos(0, 0, -1) * extrude(cover_pocket(), COVER_T + 1),                 # cover seat: the walls wrap it except at the screw ears
        # lug cavity: display tab + battery + motor, open to the back (display inserts from the back)
        zbox(-TAB_HALF, TAB_HALF, 0, LUG_IN_TOP, -1, zd(D_PCB_FRONT)),
        # USB-C: port-shaped hole through the wall, the shell slides in from inside
        Pos(0, USB_FACE_Y + 3, Z_USB) * extrude(Plane.XZ * SlotOverall(*USB_HOLE), RO),
        # XIAO USB end sunk into the wall: PCB outline + its edge parts, XIAO_FIT all round
        Pos(0, USB_FACE_Y + 1.53 - XIAO_FIT + 5, XIAO_ORIGIN[2] - 2.0) * extrude(
            RectangleRounded(17.78 + 2 * XIAO_FIT, 10, XIAO_PCB_R + XIAO_FIT), 2.5),
        # button hole + finger dimple
        Pos(-RO - 1, 0, Z_MID) * Rot(0, 90, 0) * Cylinder(BTN_HOLE_D / 2, RO - RI + 2, align=MIN),
        Pos(-RO - 1, 0, Z_MID) * Rot(0, 90, 0) * Cylinder(
            BTN_DIMPLE_D / 2, BTN_X_OUT - BTN_PLUNGER[0] + BTN_REVEAL + RO + 1, align=MIN),
        # key ring / chain slot
        Pos(0, KEY_SLOT_CY, -1) * extrude(
            RectangleRounded(KEY_SLOT_L, KEY_SLOT_W, KEY_SLOT_W / 2 - 0.05), HH + 2),
        # screw pilots
        *[zcyl(x, y, PILOT_D / 2, COVER_T - 1, COVER_T + PILOT_DEPTH) for x, y in SCREWS],
    ]
    # motor locating ring on the lug front skin, wire gap to the side; flattened where it would hit the tab tip
    zf = zd(D_PCB_FRONT)
    ring = zcyl(0, MOTOR_Y, MOTOR_D / 2 + 1.05, zf - 1.0, zf + 0.1).cut(
        zcyl(0, MOTOR_Y, MOTOR_D / 2 + 0.25, zf - 2, zf + 1),
        zbox(0, MOTOR_WIRE_SIDE * 7, MOTOR_Y - 2.5, MOTOR_Y + 2.5, zf - 2, zf + 1),
        zbox(-7, 7, MOTOR_Y - 7, TAB_TOP, zf - 2, zf + 1))
    return body.cut(*cuts).fuse(ring).clean()


def usb_plug():
    """Sacrificial plug in the USB hole, print-only: carries the hole's print roof (like a support Z-gap). Two tabs
    at the hidden inner end tie it to the hole wall; push it out from inside with a small screwdriver, then trim the tabs."""
    w, h = USB_HOLE
    y_in = USB_FACE_Y + 1.53 - XIAO_FIT - 0.05     # stops at the XIAO pocket (no hole wall behind that)
    plug = (Pos(0, y_in, Z_USB) * extrude(Plane.XZ * SlotOverall(w - 2 * PLUG_GAP_SIDE, h - 2 * PLUG_GAP_Z), 3)
            & zcyl(0, 0, RO, 0, HH))                  # flush with the outer surface
    top = Z_USB + h / 2                              # model +Z face = print floor (front face is on the bed)
    tabs = [zbox(s * 2.4, s * 2.8, y_in - 0.6, y_in, top - PLUG_GAP_Z - 0.1, top + 0.1) for s in (-1, 1)]
    return plug.fuse(*tabs)


# ---------------------------------------------------------------- back cover (carries the old midframe deck features)
POSTS = [polar(17.6, a) for a in (40, 140, 205, 335)]


def make_back_cover():
    """Plate inside the housing walls (ears at the screws), z 0..Z_DF; XIAO, battery, switch and button backer on it."""
    cover = extrude(offset(cover_pocket(), -CASE_FIT) & body_outline(), COVER_T)
    adds = [zcyl(x, y, POST_R, Z_DF - 0.1, z(D_PCB_BACK) - LEG_SHORT) for x, y in POSTS]   # display clamp posts
    # XIAO: tape pad on the shield + stop rib at the antenna end
    shield_top = XIAO_ORIGIN[2] - XIAO_SHIELD_Y
    adds += [
        zbox(-4, 4, XIAO_ORIGIN[1] - 4.05, XIAO_ORIGIN[1] + 3.95, Z_DF - 0.1, shield_top - 0.5),
        zbox(-6, 6, XIAO_PCB_TOP_Y + 0.15, XIAO_PCB_TOP_Y + 1.3, Z_DF - 0.1, z(D_XIAO_BOT + 0.2)),
    ]
    # pin rails: the XIAO's header pins press into them (USB-C plug / unplug force, X and Y)
    pin_ys = [XIAO_PIN_Y0 + 2.54 * i for i in range(XIAO_PIN_N)]
    rail_top = XIAO_ORIGIN[2] - XIAO_PCB_T - PIN_RAIL_GAP
    adds += [zbox(s * PIN_RAIL_X[0], s * PIN_RAIL_X[1], pin_ys[0] - 1.0, pin_ys[-1] + 1.0, Z_DF - 0.1, rail_top)
             & zcyl(0, 0, RI - CASE_FIT, Z_DF - 1, rail_top + 1) for s in (-1, 1)]   # USB-end corners reach the bore
    # button backer block, 4.0 back from the button (toward the XIAO, 1.7 clear of its PCB edge)
    btn_in = RI - (RI - math.sqrt(RI**2 - (BTN_BODY[1] / 2) ** 2)) - 0.05 - BTN_BODY[0]
    adds.append(zbox(-(btn_in - 0.1) + BTN_BACK, -14.6 + BTN_BACK, -3.4, 3.4, Z_DF - 0.1, Z_MID + BTN_BODY[2] / 2))
    # battery switch end stops (take the slide force; the body is taped down)
    sx, sy = SW_BODY[0] / 2, SW_BODY[1] / 2 + 0.1
    adds += [zbox(SW_X - sx, SW_X + sx, SW_Y + s * sy, SW_Y + s * (sy + 0.8), Z_DF - 0.1, Z_DF + 1.0)
             for s in (-1, 1)]
    # battery side ribs (end stops = stop rib + lug end wall)
    bx = BAT_W / 2 + BAT_GAP
    adds += [zbox(s * bx, s * (bx + 0.8), BAT_Y0 + 1.5, LUG_IN_TOP - CASE_FIT - 0.5, Z_DF - 0.1, Z_DF + 2.0)
             for s in (-1, 1)]
    cover = cover.fuse(*adds).clean()
    cuts = [battery_switch_slot(-1, COVER_T + 1),
            zbox(-BAT_W / 2 - 0.25, BAT_W / 2 + 0.25, BAT_Y0, BAT_Y0 + BAT_L, Z_DF - BAT_SINK, Z_DF + 0.1),   # battery pocket
            Pos(0, KEY_SLOT_CY, -1) * extrude(RectangleRounded(KEY_SLOT_L, KEY_SLOT_W, KEY_SLOT_W / 2 - 0.05), COVER_T + 2),
            # reset access: a pin through the cover presses the XIAO reset (bootloader / hung firmware)
            zcyl(XIAO_RST_X, USB_FACE_Y + XIAO_RST_DY, 1.0, -1, Z_DF + 1)]
    # blind pin holes through the rails, DECK_T into the cover (same pin room as the old deck)
    cuts += [zcyl(s * XIAO_PIN_X, XIAO_PIN_Y0 + 2.54 * i, PIN_HOLE_D / 2, Z_DF - DECK_T, Z_DF + 10)
             for s in (-1, 1) for i in range(XIAO_PIN_N)]
    for x, y in SCREWS:
        cuts += [zcyl(x, y, SCREW_CLR_D / 2, -1, COVER_T + 1), zcyl(x, y, CB_D / 2, -1, CB_DEPTH)]
    return cover.cut(*cuts).clean()


def battery_switch_slot(z0, z1):
    """Actuator slot through the cover: actuator width + travel + 0.4 along Y, thickness + 0.4 along X."""
    hy, hx = (SW_ACT_W + SW_TRAVEL + 0.4) / 2, (SW_ACT_T + 0.4) / 2
    return zbox(SW_X - hx, SW_X + hx, SW_Y - hy, SW_Y + hy, z0, z1)


# ---------------------------------------------------------------- components
def make_button():
    bx, by, bz = BTN_BODY
    pl, pd = BTN_PLUNGER
    x_out = BTN_TIP_X + BTN_PLUNGER[0]      # button body front face: plunger tip sits BTN_GAP_IN behind the bore wall
    body = zbox(x_out, x_out + bx, -by / 2, by / 2, Z_MID - bz / 2, Z_MID + bz / 2)
    plunger = Pos(x_out + 0.1, 0, Z_MID) * Rot(0, -90, 0) * Cylinder(pd / 2, pl + 0.1, align=MIN)
    return body.fuse(plunger)


BTN_GAP_IN = 1.0             # measured 1-1.5: bore wall (at the button) -> the button's pressable plunger tip, inward
CAP_STEM_D, CAP_FL_D, CAP_FL_T, CAP_BOSS_D = 3.7, 5.4, 0.6, 3.0   # stem in the Ø4.1 hole | retaining flange inside | boss on the plunger
CAP_PROUD = -0.2             # stem tip 0.2 below the skin, inside the finger dimple
BTN_TIP_X = -(RI - BTN_GAP_IN)                       # plunger tip x (pressed face of the button)
CAP_FL_X = -math.sqrt(RI**2 - (CAP_FL_D / 2) ** 2) + 0.05   # flange rests on the bore wall (0.05 clear at its edges)


def make_button_cap_local():
    """Press pin, printed flange-down (z=0 = boss face on the plunger tip, +z outward). Fits from inside, before the button:
    stem through the wall hole, flange behind the wall keeps it in, boss bridges the 1-1.5 gap to the plunger."""
    z_fl0 = BTN_TIP_X - (CAP_FL_X + CAP_FL_T)         # boss length (flange inner face)
    z_fl1 = z_fl0 + CAP_FL_T
    z_tip = BTN_TIP_X - (-RO - CAP_PROUD)
    r = CAP_STEM_D / 2
    return (Cylinder(CAP_BOSS_D / 2, z_fl0 + 0.1, align=MIN)
            .fuse(Pos(0, 0, z_fl0) * Cylinder(CAP_FL_D / 2, CAP_FL_T, align=MIN),
                  Pos(0, 0, z_fl1 - 0.1) * Cylinder(r, z_tip - z_fl1 - 0.2, align=MIN),
                  Pos(0, 0, z_tip - 0.3) * Cone(r, r - 0.3, 0.3, align=MIN)))


def make_button_cap():
    return Pos(BTN_TIP_X, 0, Z_MID) * Rot(0, -90, 0) * make_button_cap_local()


def make_xiao():
    plane = Plane(origin=XIAO_ORIGIN, x_dir=(0, -1, 0), z_dir=(1, 0, 0))
    return Compound(import_step(str(XIAO_STEP)).solids()).moved(Location(plane))


def make_battery_switch():
    bx, by, bz = SW_BODY
    body = zbox(SW_X - bx / 2, SW_X + bx / 2, SW_Y - by / 2, SW_Y + by / 2, Z_DF, Z_DF + bz)
    ay = SW_Y + SW_TRAVEL / 2     # actuator at one end of its travel
    act = zbox(SW_X - SW_ACT_T / 2, SW_X + SW_ACT_T / 2, ay - SW_ACT_W / 2, ay + SW_ACT_W / 2,
               Z_DF - SW_ACT_L, Z_DF + 0.1)
    return body.fuse(act)


if __name__ == "__main__":
    parts = {"front_housing": make_front_housing(), "back_cover": make_back_cover()}
    others = {"button": make_button(), "button_cap": make_button_cap(), "battery_switch": make_battery_switch(), "xiao": make_xiao(),
              "battery": zbox(-BAT_W / 2, BAT_W / 2, BAT_Y0, BAT_Y0 + BAT_L, Z_DF - BAT_SINK, Z_DF - BAT_SINK + BAT_T + BAT_SWELL),
              "motor": zcyl(0, MOTOR_Y, MOTOR_D / 2, zd(D_PCB_FRONT) - MOTOR_T, zd(D_PCB_FRONT)),
              "display_pcb": zcyl(0, 0, DISP_PCB_D / 2, zd(D_PCB_BACK), zd(D_PCB_FRONT)),
              "screws": Compound([zcyl(x, y, SCREW_D / 2, CB_DEPTH, CB_DEPTH + SCREW_L) for x, y in SCREWS])}
    assert CB_DEPTH + SCREW_L <= COVER_T + PILOT_DEPTH
    names, everything = list(parts) + list(others), {**parts, **others}
    bad = []
    for i, n1 in enumerate(names):
        for n2 in names[i + 1:]:
            if n1 in others and n2 in others:
                continue
            r = everything[n1] & everything[n2]
            v = r.volume if r else 0.0
            if v > 0.01 and {n1, n2} not in ({"front_housing", "screws"}, {"back_cover", "screws"}):   # screws cut threads
                bad.append(f"{n1} x {n2}: {v:.2f} mm3")
    out = HERE / "print"
    out.mkdir(exist_ok=True)
    for name, part in parts.items():
        if name == "front_housing":
            part = Rot(180, 0, 0) * part.fuse(usb_plug()).clean()   # front face on the bed; plug only in the print
        bb = part.bounding_box()
        part = Pos(-bb.center().X, -bb.center().Y, -bb.min.Z) * part
        export_stl(part, str(out / f"v7s_{name}.stl"), tolerance=0.01, angular_tolerance=0.1)
        print(f"{name}: {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm  vol={part.volume:.0f} mm3")
    export_stl(make_button_cap_local(), str(out / "v7s_button_cap.stl"), tolerance=0.01, angular_tolerance=0.1)
    print(f"H={H:.2f}  HH={HH:.2f}  bore=Ø{2 * RI:.2f}  OD={2 * RO:.2f}  boss reach r={SCREW_RR + BOSS_R:.2f}  "
          f"length={RO + LUG_TOP:.2f}  lug_width={2 * LUG_HALF:.2f}  screws={[(round(x, 2), round(y, 2)) for x, y in SCREWS]}")
    print("interference:", "none" if not bad else "\n  " + "\n  ".join(bad))
