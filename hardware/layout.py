"""
Single source of truth for the mechanical layout ("sandwich" design).

The PCB IS the middle layer of the enclosure: its outline is the device
outline.  A printed front shell sits on the PCB's front; a printed back cover
("hump") covers only the top part of the PCB's back, where every back-side
component lives.  The rest of the PCB back is exposed.

Coordinates in mm, viewed from the FRONT, origin at the top-left of the PCB's
bounding box, +x right, +y DOWN (KiCad).  z = 0 is the PCB front surface.
Everything visible is mirror-symmetric about x = AXIS_X.

`python3 layout.py` writes ../case/layout.scad and layout.json.
"""

import json
import math
import pathlib

# --------------------------------------------------------------------------
# Display: Sharp LS032B7DD02 (spec LD-29205C, fig. 14-1), landscape, FPC
# leaving the glass on the RIGHT-hand short edge, down through a PCB slot.
# --------------------------------------------------------------------------
GLASS_W = 76.00
GLASS_H = 47.02
GLASS_T = 0.705
ACTIVE_W = 68.072
ACTIVE_H = 42.672
ACTIVE_CX_FROM_FPC_EDGE = 39.784   # active centre from the FPC-side glass edge
FPC_LEN = 13.63                    # +-0.5, glass edge to tip (VERIFY ON THE PART)
FPC_ROOT_W = 9.47

# --------------------------------------------------------------------------
# Front shell walls and the slot set the outline
# --------------------------------------------------------------------------
WALL = 1.4               # front-shell side wall (sits on the PCB perimeter)
SLOT_GAP = 0.8           # glass edge -> slot
SLOT_W = 1.6
SLOT_TO_WALL = 0.2
BEZEL_EXTRA = 0.0        # widen all bezels if a bigger CORNER_R makes the glass hit the wall
CORNER_R = 8.0           # outline corner radius (PCB, shells)

_right = ACTIVE_CX_FROM_FPC_EDGE + SLOT_GAP + SLOT_W + SLOT_TO_WALL + BEZEL_EXTRA + WALL
AXIS_X = _right
PCB_W = round(2 * _right, 3)
BEZEL = _right - ACTIVE_W / 2                   # side bezel (top is made equal)
PCB_T = 1.6

GLASS_X1 = AXIS_X + ACTIVE_CX_FROM_FPC_EDGE
GLASS_X0 = GLASS_X1 - GLASS_W
GLASS_Y0 = round(BEZEL - (GLASS_H - ACTIVE_H) / 2, 3)   # top bezel == side bezel
GLASS_Y1 = GLASS_Y0 + GLASS_H
ACTIVE_CX = AXIS_X
ACTIVE_CY = GLASS_Y0 + GLASS_H / 2
FPC_CY = ACTIVE_CY
WIN_R = 1.5

SLOT_X0 = GLASS_X1 + SLOT_GAP
SLOT_X1 = SLOT_X0 + SLOT_W
SLOT_LEN = 12.0
SLOT_Y0 = FPC_CY - SLOT_LEN / 2
SLOT_Y1 = FPC_CY + SLOT_LEN / 2

PCB_H = round(GLASS_Y1 + 36.4, 3)

# --------------------------------------------------------------------------
# Buttons: Omron B3FS-1000P SMD tact switches (6 x 6 x 3.1 mm), front side,
# hand-soldered.  Mirrored about AXIS_X.
# --------------------------------------------------------------------------
SW_BODY = 6.0
SW_PLUNGER_TOP = 3.1

CTRL_DX = 24.0
CTRL_Y = GLASS_Y1 + 16.7
DPAD_C = (AXIS_X - CTRL_DX, CTRL_Y)
DPAD_OFFSET = 7.0
DPAD_SPAN = 22.0
DPAD_ARM_W = 8.0
AB_C = (AXIS_X + CTRL_DX, CTRL_Y)
BTN_A = (AB_C[0] + 6.0, AB_C[1] - 3.5)
BTN_B = (AB_C[0] - 6.0, AB_C[1] + 3.5)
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

# --------------------------------------------------------------------------
# Front stack heights
# --------------------------------------------------------------------------
FLANGE_T = 0.8
FACE_IN_CTRL = SW_PLUNGER_TOP + FLANGE_T + 0.1      # inner face over the buttons
DISPLAY_Z1 = FACE_IN_CTRL - 0.1                      # glass front just under the face
DISPLAY_Z0 = DISPLAY_Z1 - GLASS_T
DISPLAY_TAPE_T = 0.5
DISPLAY_BED_T = round(DISPLAY_Z0 - DISPLAY_TAPE_T, 3)
FACE_T = 1.4
Z_TOP = FACE_IN_CTRL + FACE_T

# FPC connector (FH34SRJ-10S-0.5SH) on the back, mouth facing +x (the slot).
# Ribbon budget (13.63 nominal): ~1.1 flat + 0.8 bend + ~4.5 drop + 0.8 bend
# + ~3.2 gap + ~3 insertion.
FPC_CONN_MOUTH_X = SLOT_X0 - 2.9
FPC_CONN_Y = FPC_CY

# --------------------------------------------------------------------------
# Back cover ("hump"): covers y = 0 .. HUMP_Y1 of the PCB back, flush with
# the PCB on the top and sides, R16 corners at the bottom too.
# --------------------------------------------------------------------------
HUMP_Y1 = 62.0            # outer lower edge of the cover
HUMP_SKIN = 1.4
HUMP_DEPTH = 6.2          # inside depth: battery 5.0 + tape + margin
Z_BACK_MIN = -PCB_T - HUMP_DEPTH - HUMP_SKIN

# Everything on the PCB back lives inside the cover:
# ESP32-S3FH4R2 bare chip (7 x 7 mm QFN-56) on the back, right of the USB-C,
# with its RF corner up towards the U.FL socket at the top edge.
ESP_W, ESP_L = 7.0, 7.0
ESP_C = (58.0, 12.5)
# 2.4 GHz flex antenna (adhesive, U.FL pigtail) stuck to the cover's ceiling
# over the right-hand strip: clear of the battery pouch and the USB-C shell.
ANT_POCKET = (73.5, 10.0, 11.0, 38.0)        # x0, y0, w, h (recess in the cover ceiling)
USB_X = AXIS_X                     # USB-C centred on the TOP edge
USB_W, USB_H = 8.94, 3.26
USB_Z = -PCB_T - USB_H / 2
# 503450 (~1000 mAh) standing upright on the left, leads at the bottom.
BATTERY = dict(x0=14.5, y0=9.5, w=34.0, h=50.0, t=5.0)
BATT_CONN = (53.0, 52.0)           # JST-PH right of the pack's bottom end
# BOOT + RESET: Alps SKRTLAE010 right-angle (side-push) SMD tacts on the back at
# the right-hand edge, below the FPC slot.  Plungers poke into two small holes
# in the cover's side wall, recessed: press with a pin.
SIDE_BTN_Y = (41.5, 47.0)          # (BOOT, RESET)
SIDE_BTN_PLUNGER_X = PCB_W - 0.6   # plunger tip, inside the cover's side-wall hole
SIDE_BTN_Z = -PCB_T - 1.7          # plunger centre height

# --------------------------------------------------------------------------
# Screws: M2 ISO 7380 hex-socket button heads, all inserted from the BACK, into
# M2 hex nuts embedded in the front shell's columns (pause the print).  The
# front face has no holes.  Four pass through the back cover (flush in
# counterbores), two (bottom corners) go straight in from the exposed PCB back.
# --------------------------------------------------------------------------
# Every screw sits on its corner's 45-degree diagonal, i.e. the same distance
# SCREW_EDGE from both edges of the part it holds (cover corners and the PCB's
# bottom corners), as deep as the embedded nut allows: nut centre at
# CORNER_R - SCREW_INSET from the corner arc's centre.
SCREW_INSET = 3.6
COLUMN_R = 3.4           # front-shell nut column radius, from the PCB up to COLUMN_STEP_Z
COLUMN_TOP_R = 2.2       # narrower above that, so it clears the glass edge
COLUMN_STEP_Z = 3.0      # (nut pocket ceiling is 2.8; glass back is at DISPLAY_Z0)
SCREW_EDGE = round(CORNER_R - (CORNER_R - SCREW_INSET) / math.sqrt(2), 3)
_e = SCREW_EDGE
SCREWS_COVER = [(_e, _e), (PCB_W - _e, _e),                              # cover top corners
                (_e, HUMP_Y1 - _e), (PCB_W - _e, HUMP_Y1 - _e)]          # cover lower corners
SCREWS_BOTTOM = [(_e, PCB_H - _e), (PCB_W - _e, PCB_H - _e)]             # PCB bottom corners
MOUNT_HOLES = SCREWS_COVER + SCREWS_BOTTOM
MOUNT_HOLE_D = 2.4


def _check():
    """Fail loudly on the obvious collisions."""
    R = CORNER_R
    # glass corners vs. the front-shell cavity (outline inset by WALL)
    for gx, cx in ((GLASS_X0, R), (GLASS_X1, PCB_W - R)):
        d = math.hypot(gx - cx, GLASS_Y0 - R)
        assert d <= R - WALL - 0.1, f"glass corner hits the wall ({d:.2f})"
    # every screw's nut (corner radius 2.43 + 1 mm wall) inside its corner arc
    arcs = [(R, R), (PCB_W - R, R), (R, HUMP_Y1 - R), (PCB_W - R, HUMP_Y1 - R),
            (R, PCB_H - R), (PCB_W - R, PCB_H - R)]
    for (x, y), (cx, cy) in zip(SCREWS_COVER + SCREWS_BOTTOM, arcs):
        d = math.hypot(x - cx, y - cy)
        assert d <= R - SCREW_INSET + 0.01, f"screw {(x, y)} too close to its corner ({d:.2f})"
    # the narrow top of each column clears the glass (point-to-rectangle distance)
    assert COLUMN_STEP_Z <= DISPLAY_Z0 - 0.1
    for (x, y) in MOUNT_HOLES:
        dx = max(GLASS_X0 - x, 0, x - GLASS_X1)
        dy = max(GLASS_Y0 - y, 0, y - GLASS_Y1)
        assert math.hypot(dx, dy) >= COLUMN_TOP_R + 0.25, f"screw {(x, y)} hits the glass"
        # caps (flanges start above the column step, so the narrow radius applies)
        for (bx, by), d in ((BTN_A, BTN_AB_D), (BTN_B, BTN_AB_D), (BTN_MENU, BTN_MENU_D)):
            assert math.hypot(x - bx, y - by) > COLUMN_TOP_R + d / 2 + 1.2 + 0.1, f"screw {(x, y)} hits a cap"
        for k, (sx, sy) in SWITCHES.items():   # switch bodies + pads (8 x 6 mm) vs the full column
            ddx = max(abs(x - sx) - 4.8, 0); ddy = max(abs(y - sy) - 3.0, 0)
            assert math.hypot(ddx, ddy) > COLUMN_R + 0.3, f"screw {(x, y)} hits {k}"


def export():
    _check()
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
    print(f"PCB / device outline {PCB_W:.1f} x {PCB_H:.1f} mm, R{CORNER_R}")
    print(f"bezel {BEZEL:.2f} mm; thickness {Z_TOP + PCB_T:.1f} mm (bottom), {Z_TOP - Z_BACK_MIN:.1f} mm (hump)")


if __name__ == "__main__":
    export()
