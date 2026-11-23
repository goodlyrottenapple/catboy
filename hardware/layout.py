"""
Single source of truth for the mechanical layout.

Coordinates are in mm, viewed from the FRONT of the device (the display side),
origin at the top-left corner of the PCB, +x to the right, +y DOWN (KiCad
convention).  z = 0 is the top (front) surface of the PCB, +z towards the user.

Design rules this file encodes:
  * the case is mirror-symmetric about x = AXIS_X (the centre of the visible
    display area), even though the PCB itself is not;
  * bezels are as thin as the glass allows: the FPC wraps around the right
    board edge, the board top edge is flush with the glass;
  * the back shell is "shrink-wrapped": deep only behind the display (battery,
    ESP32), wedging down to a thin grip area.

`python3 layout.py` writes ../case/layout.scad and layout.json.
"""

import json
import pathlib

# --------------------------------------------------------------------------
# Display: Sharp LS032B7DD02 (spec LD-29205C, fig. 14-1), mounted landscape,
# FPC leaving the glass on the RIGHT-hand short edge.
# --------------------------------------------------------------------------
GLASS_W = 76.00          # along x (the 536-pixel axis)
GLASS_H = 47.02          # along y (the 336-pixel axis)
GLASS_T = 0.705
ACTIVE_W = 68.072
ACTIVE_H = 42.672
ACTIVE_CX_FROM_FPC_EDGE = 39.784   # active-area centre from the FPC-side glass edge
FPC_LEN = 13.63          # +-0.5, glass edge to FPC tip  (VERIFY ON THE REAL PART)
FPC_ROOT_W = 9.47        # widest part of the FPC near the glass (upper bound)

# --------------------------------------------------------------------------
# Case walls (needed here because they set the board size)
# --------------------------------------------------------------------------
WALL = 1.4
CLR = 0.3                # board edge to inner wall
FPC_WRAP_GAP = 0.6       # glass edge -> board edge on the FPC side
FPC_WRAP_ROOM = 1.3      # board edge -> inner wall on the FPC side (ribbon bend)
BEZEL_EXTRA = 1.0        # extra width on every side: the price of the large corner
                         # radius (the glass's top-right corner must clear the wall)

# --------------------------------------------------------------------------
# PCB outline, derived so the case is symmetric about the active-area centre
# --------------------------------------------------------------------------
_right_inactive = ACTIVE_CX_FROM_FPC_EDGE           # active centre -> glass FPC edge
_half_outer = _right_inactive + FPC_WRAP_GAP + FPC_WRAP_ROOM + BEZEL_EXTRA + WALL
AXIS_X = _half_outer - WALL - CLR - BEZEL_EXTRA      # board left edge is x = 0
PCB_W = round(AXIS_X + _right_inactive + FPC_WRAP_GAP, 2)
PCB_T = 1.6
CASE_CORNER_R = 16.0      # plan-view corner radius of the case (iPhone-like)
# The PCB outline is: rect(0, 0, PCB_W, PCB_H)  INTERSECT  (case cavity inset by
# CLR)  MINUS  a SCREW_NOTCH_R circle at every screw (these become holes or edge
# notches).  The board is sandwiched between the shells; it carries no load.

GLASS_X1 = AXIS_X + _right_inactive
GLASS_X0 = GLASS_X1 - GLASS_W
# Top bezel == side bezel: the active area sits the same distance from the top
# outer edge as from the left/right outer edges.
_side_bezel = _half_outer - ACTIVE_W / 2
GLASS_Y0 = round(_side_bezel - WALL - CLR - (GLASS_H - ACTIVE_H) / 2, 3)
GLASS_Y1 = GLASS_Y0 + GLASS_H
ACTIVE_CX = AXIS_X
ACTIVE_CY = GLASS_Y0 + GLASS_H / 2
FPC_CY = ACTIVE_CY

CASE_X0 = AXIS_X - _half_outer          # outer extents of the case (plan view)
CASE_X1 = AXIS_X + _half_outer
CASE_Y0 = -CLR - WALL
WIN_R = 1.5               # corner radius of the display window

# Display stack on the PCB front: printed bed frame + foam tape.
DISPLAY_BED_T = 3.5
DISPLAY_TAPE_T = 0.5
DISPLAY_Z0 = DISPLAY_BED_T + DISPLAY_TAPE_T          # back of glass
DISPLAY_Z1 = DISPLAY_Z0 + GLASS_T                    # front of glass

# FPC connector (Hirose FH34SRJ-10S-0.5SH) on the BACK, mouth facing +x
# (towards the board edge the ribbon wraps around).  Ribbon budget, nominal
# 13.63 mm:  0.6 flat + 0.8 bend + ~5.3 drop + 0.8 bend + gap + ~3 insertion
FPC_CONN_MOUTH_X = PCB_W - 2.6
FPC_CONN_Y = FPC_CY

# --------------------------------------------------------------------------
# Buttons: Omron B3F-1000 6x6 THT tact switches on the FRONT (hand-soldered).
# Everything mirrored about AXIS_X.
# --------------------------------------------------------------------------
SW_BODY = 6.0
SW_BODY_H = 3.5
SW_PLUNGER_TOP = 4.3      # B3F-1000; B3F-1020/1022 would be 5.0

CTRL_DX = 24.0            # d-pad / A-B cluster centre distance from the axis
CTRL_Y = GLASS_Y1 + 16.7
DPAD_C = (AXIS_X - CTRL_DX, CTRL_Y)
DPAD_OFFSET = 7.0
DPAD_SPAN = 22.0
DPAD_ARM_W = 8.0

AB_C = (AXIS_X + CTRL_DX, CTRL_Y)
BTN_A = (AB_C[0] + 6.0, AB_C[1] - 4.5)
BTN_B = (AB_C[0] - 6.0, AB_C[1] + 4.5)
BTN_AB_D = 10.0

BTN_MENU = (AXIS_X, GLASS_Y1 + 6.2)
BTN_MENU_D = 6.0

SWITCHES = {
    "SW_UP":    (DPAD_C[0], DPAD_C[1] - DPAD_OFFSET),
    "SW_DOWN":  (DPAD_C[0], DPAD_C[1] + DPAD_OFFSET),
    "SW_LEFT":  (DPAD_C[0] - DPAD_OFFSET, DPAD_C[1]),
    "SW_RIGHT": (DPAD_C[0] + DPAD_OFFSET, DPAD_C[1]),
    "SW_A": BTN_A,
    "SW_B": BTN_B,
    "SW_MENU": BTN_MENU,
}

PCB_H = round(GLASS_Y1 + 34.7, 2)

# --------------------------------------------------------------------------
# Back-side parts that matter mechanically
# --------------------------------------------------------------------------
ESP_W, ESP_L = 18.0, 25.5
ESP_C = (ESP_L / 2, 5.0 + 30.0 + 2.0 + ESP_W / 2)   # below the battery; antenna flush with LEFT edge
ESP_ANT_LEN = 6.5

USB_X = AXIS_X                     # USB-C centred on the bottom edge, back side
USB_W, USB_H = 8.94, 3.26
USB_Z = -PCB_T - USB_H / 2

PWR_SW_X = AXIS_X                  # slide switch centred on the top edge, back side
PWR_SW_Z = -PCB_T - 0.75

BOOT_BTN = (AXIS_X - 8.0, GLASS_Y1 + 11.7)    # small SMD tacts, poked through the back
RESET_BTN = (AXIS_X + 8.0, GLASS_Y1 + 11.7)

# 503040 LiPo, landscape, centred on the axis at the top (under the plateau),
# clear of the centred power switch; leads exit the right-hand short side into
# the JST-PH beside it.
BATTERY = dict(x0=AXIS_X - 20.0, y0=5.0, w=40.0, h=30.0, t=5.0)
BATT_CONN = (BATTERY["x0"] + BATTERY["w"] + 4.5, BATTERY["y0"] + BATTERY["h"] / 2)

# Fastening: four M2x10 hex-socket button-head screws (ISO 7380) in the
# corners, inserted from the FRONT (heads visible, flush in counterbores) into
# M2 hex nuts embedded in the back shell during printing.  Each screw runs
# through a front-shell column that passes the board via a SCREW_NOTCH_R
# clearance cut; the board is clamped between the column's foot and the back
# standoff.
_sx = AXIS_X - 32.884      # 8.5 mm in from the board's left edge
MOUNT_HOLES = [(_sx, GLASS_Y0 - 3.2), (2 * AXIS_X - _sx, GLASS_Y0 - 3.2),
               (_sx, PCB_H - 3.9), (2 * AXIS_X - _sx, PCB_H - 3.9)]
SCREW_NOTCH_R = 2.5
MOUNT_HOLE_D = 2.2

# Back: flat and thin everywhere, plus a full-width raised plateau across the
# top (current-iPhone camera-plateau style) housing the battery + connector.
BACK_THIN = 3.8                    # ESP32 module (3.1) / USB-C (3.26) + margin
BACK_DEEP = 6.2                    # inside the hump: battery (5.0) + tape + margin
HUMP_Y = (-20.0, BATTERY["y0"] + BATTERY["h"] + 1.2)   # plateau runs from the top edge to here
BACK_CLEARANCE = BACK_DEEP


def export():
    g = {k: v for k, v in globals().items() if k.isupper()}
    root = pathlib.Path(__file__).resolve().parent.parent
    (root / "hardware" / "layout.json").write_text(json.dumps(g, indent=1))
    lines = ["// GENERATED by hardware/layout.py -- do not edit\n"]
    for k, v in g.items():
        if k == "SWITCHES":
            continue
        if k == "BATTERY":
            v = [v["x0"], v["y0"], v["w"], v["h"], v["t"]]
        if isinstance(v, tuple):
            v = list(v)
        if isinstance(v, float):
            v = round(v, 4)
        lines.append(f"{k} = {json.dumps(v)};\n")
    (root / "case" / "layout.scad").write_text("".join(lines))
    print(f"PCB {PCB_W} x {PCB_H} mm, case {CASE_X1 - CASE_X0:.1f} x {PCB_H + 2 * (CLR + WALL):.1f} mm")
    print(f"bezel: sides {AXIS_X - ACTIVE_W / 2 - CASE_X0:.2f} mm, top {GLASS_Y0 + (GLASS_H - ACTIVE_H) / 2 - CASE_Y0:.2f} mm")


if __name__ == "__main__":
    export()
