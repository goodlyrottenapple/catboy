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
BTN_MENU = (AXIS_X + 6.0, GLASS_Y1 + 6.2)      # HOME / Start
BTN_SELECT = (AXIS_X - 6.0, GLASS_Y1 + 6.2)    # Select (its mirror image)
BTN_MENU_D = 6.0

SWITCHES = {
    "SW_UP":    (DPAD_C[0], DPAD_C[1] - DPAD_OFFSET),
    "SW_DOWN":  (DPAD_C[0], DPAD_C[1] + DPAD_OFFSET),
    "SW_LEFT":  (DPAD_C[0] - DPAD_OFFSET, DPAD_C[1]),
    "SW_RIGHT": (DPAD_C[0] + DPAD_OFFSET, DPAD_C[1]),
    "SW_A": BTN_A,
    "SW_B": BTN_B,
    "SW_MENU": BTN_MENU,
    "SW_SELECT": BTN_SELECT,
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
HUMP_Y1 = 63.5            # outer lower edge of the cover
HUMP_SKIN = 1.4
HUMP_DEPTH = 6.8          # inside depth: battery 5.8 + 0.6 tape + 0.4 margin
Z_BACK_MIN = -PCB_T - HUMP_DEPTH - HUMP_SKIN

# Everything on the PCB back lives inside the cover:
# RP2354A (7 x 7 mm QFN-60, 2 MB flash in package) right of the battery, with
# Raspberry Pi's reference regulator/decoupling block around it (mirrored).
RP_W, RP_L = 7.0, 7.0
RP_C = (63.5, 39.5)
# Wi-Fi: Ai-Thinker ESP-12F (ESP8266, 16 x 24 mm castellated module, PCB
# antenna) standing at the top edge, antenna end up.  Nothing else is placed
# within WIFI_CLEAR of it, so it can be left off and hand-soldered later; no
# copper at all under its antenna (both layers).
WIFI_W, WIFI_L = 16.0, 24.0
WIFI_X0, WIFI_Y0 = 58.0, 1.8                 # module body top-left (0.4 mm inside the cover's 1.4 mm top wall)
WIFI_ANT_L = 7.6                             # antenna end of the body (top pins start at 8.0)
WIFI_CLEAR = 3.0
USB_X = AXIS_X                     # USB-C centred on the TOP edge
USB_W, USB_H = 8.94, 3.26
USB_Z = -PCB_T - USB_H / 2
# Jauch LP523450JU+PCM+2 WIRES 70MM (950 mAh, 52.5 x 34.8 x 5.8 mm, Digi-Key
# 1908-1366-ND) standing upright on the left, just below the USB-C, its
# protection board and wire leads at the bottom.
BATTERY = dict(x0=13.9, y0=8.2, w=34.8, h=52.5, t=5.8)
# Two hand-solder pads for the pack's wire leads, alone in the empty strip left
# of the pack near its lead end (the leads leave the cover's battery fence at
# the bottom-left corner).
BATT_CONN = (7.2, 50.5)
# RESET (RP2354 RUN): a basic TS-1187A top-push tact on the back, pressed with a
# paperclip through a pinhole in the cover.  BOOTSEL is the front B button
# (held while resetting).
RUN_BTN = (68.8, 57.6)
RUN_BTN_H = 1.5                    # switch height above the PCB back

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
COLUMN_R = 3.4           # front-shell nut column radius, PCB to face (one that reaches the glass
                         # has the glass pocket cut out of it, tapering at 45 deg below the glass)
SCREW_EDGE = round(CORNER_R - (CORNER_R - SCREW_INSET) / math.sqrt(2), 3)
_e = SCREW_EDGE
SCREWS_COVER = [(_e, _e), (PCB_W - _e, _e),                              # cover top corners
                (_e, HUMP_Y1 - _e), (PCB_W - _e, HUMP_Y1 - _e)]          # cover lower corners
SCREWS_BOTTOM = [(_e, PCB_H - _e), (PCB_W - _e, PCB_H - _e)]             # PCB bottom corners
MOUNT_HOLES = SCREWS_COVER + SCREWS_BOTTOM
MOUNT_HOLE_D = 2.4

# Speaker (PUI AS02008MR-LW152-R, 20 mm x 3.2 mm, wire leads): inside the back
# cover, held in a pocket + ring on the cover's ceiling, firing through a grille
# in the back face.  It hangs over the low parts right of the RP2354 (its
# underside is ~4.2 mm above the PCB back; nothing there is over ~3.2 mm).
SPK_C = (74.0, 40.0)
SPK_D, SPK_T = 20.0, 3.2
SPK_POCKET = 0.6           # recess into the cover skin (skin left under it: HUMP_SKIN - this)
SPK_RING_H = 1.5           # retaining ring below the ceiling
SPK_PADS = (11.0, 57.4)    # its wire pads (through-hole, hand-solder, stacked vertically): by the
                           # battery's bottom-left corner, next to J3 and clear of the fine SMD parts.
                           # The leads run down from the speaker and along the gap between the battery's
                           # bottom edge and the cover wall (under the fence), out of its lead gap.
SPK_PADS_ROT = 90

# Power switch (C&K OS102011MA1QN1, right-angle through-hole slide, hand-
# soldered) on the back by the left edge.  It only switches the power-path
# FET's gate (microamps).  Game Boy style: its lever stops inside the case and
# a printed slider riding in a slot in the cover's side wall (knob face
# recessed, a block behind the wall that can't pass the slot and that holds the
# lever in a pocket) carries it.
PWR_SW = (7.4, 40.0)       # footprint origin (pin 1); y <= ~44 (the battery trunk runs at y 48)
PWR_SW_ROT = 90            # lever towards -x; tip at x = PWR_SW[0] - 6.2, body front at PWR_SW[0] - 2.2
PWR_LEVER_Z = (1.68, 3.68)                    # lever below the PCB back (from the KiCad model)
PWR_LEVER_C = (PWR_SW[1] - 1.0, PWR_SW[1] - 3.0)   # lever centre y in its two positions (model shows the first)
SLIDER_KNOB = (4.0, 2.8)   # knob length (along the edge) x height, in the wall slot
SLIDER_RECESS = 0.3        # knob face below the wall's outer surface
SLIDER_CLR = 0.15          # per side, knob in slot / lever in pocket
SLIDER_OVER = (3.0, 1.2)   # block behind the wall: overlap past the slot (along, across)

# Display-bed registration: a round NPTH hole and an NPTH slot pointing at it,
# both milled through the PCB under the bed (hole: x and y; slot: rotation),
# with printed pegs under the bed dropping into them.  add_slots.py places them
# after routing at the most open copper-free spots near these targets (in the
# wide empty area under the battery) and writes the result to
# case/reg_slots.scad, which the bed's pegs use.  Pegs stop short of the back.
REG_TARGETS = [(14.0, 24.0), (44.0, 44.0)]   # (hole, slot)
REG_SEARCH = 11.0                            # +- search box around each target
REG_HOLE_D = 2.0
REG_SLOT_W, REG_SLOT_L = 1.6, 4.0            # JLC: slot width >= 1.0
REG_PEG_CLEAR = 0.12                         # per side
REG_PEG_H = 1.2                        # < PCB_T (1.6)
# Case registration: the front shell pegs into the two hidden tooling holes
# (TH1/TH2, top left and right, under the cover) from posts on its side walls;
# the cover pegs into two more holes straight below them (same x), from posts
# on its own side walls.  All four are inside the cover's footprint, so hidden
# front and back.  add_slots.py places the cover's two (copper-free, clear of
# the back parts) near CASE_PEG_Y and writes everything to reg_slots.scad.
CASE_PEG_D = 1.1           # cover peg; its PCB hole is CASE_PEG_D + 2 * REG_PEG_CLEAR
CASE_PEG_Y = 54.5          # target y of the cover's holes (below the power-switch slider, above the lower screws)
CASE_PEG_SEARCH = 4.0      # +- along y
CASE_POST_R = 1.5          # post round each peg, merging into the side wall
# JLC assembly tooling holes: 1.152 mm NPTH (exactly, or JLC drills its own
# wherever it likes), mask opening +0.148, as far apart as practical.  Two are
# hidden (inside the back cover's footprint, so covered front and back), placed
# by add_slots.py after routing at the copper-free spot nearest each target
# (the cover's top corners); the third is the lanyard hole, bottom centre.
TOOL_D, TOOL_MASK = 1.152, 0.148
TOOL_TARGETS = [(2.6, 12.0), (PCB_W - 2.6, 12.0)]
TOOL_SEARCH = 12.0
# Lanyard: the third tooling hole, on the axis near the bottom edge.  A phone-
# strap loop goes in through it from the back and out of the front shell's
# bottom edge through a curved tunnel (up from the hole, bending out through the
# wall); the FR4 strip between the hole and the edge (plus the shell) is the bar.
LANYARD = (AXIS_X, round(PCB_H - 3.0, 3))
LANYARD_TUNNEL_D = 1.6     # in the shell (the PCB hole is 1.152: strap loop <= ~1 mm)
LANYARD_BEND_R = 2.2       # tunnel centreline bend radius (vertical -> out through the wall)
# pockets under the bed (x, y, r; 1 mm deep) for the USB-C shell legs (J1's
# THT tabs) whose solder pokes through the front of the board
BED_RELIEFS = [(39.45, 6.84, 1.4), (48.11, 6.84, 1.4)]
# ...and over any through-hole wire pad (J3 battery, J4 speaker) that lands under
# the bed: the trimmed lead and its solder fillet stand proud of the front
WIRE_PITCH, WIRE_DRILL, WIRE_PAD = 3.0, 1.0, 2.0     # lib/handheld.pretty/WIRE_THT_2
_bed = (GLASS_X0 + 0.2, GLASS_Y0 + 0.2, GLASS_X0 + GLASS_W - 0.2, GLASS_Y0 + GLASS_H - 0.2)
for _px, _py, _r in ([(PWR_SW[0], PWR_SW[1] - 2 * _i, 1.3) for _i in range(3)] +       # switch pins
                     [(PWR_SW[0], PWR_SW[1] + 2.1, 2.1), (PWR_SW[0], PWR_SW[1] - 6.1, 2.1)]):   # and tabs
    if _bed[0] - _r < _px < _bed[2] + _r and _bed[1] - _r < _py < _bed[3] + _r:
        BED_RELIEFS.append((round(_px, 3), round(_py, 3), _r))
for (_cx, _cy), _vert in ((BATT_CONN, False), (SPK_PADS, SPK_PADS_ROT % 180 == 90)):
    for _d in (-WIRE_PITCH / 2, WIRE_PITCH / 2):
        _px, _py = (_cx, _cy + _d) if _vert else (_cx + _d, _cy)
        if _bed[0] - 1.6 < _px < _bed[2] + 1.6 and _bed[1] - 1.6 < _py < _bed[3] + 1.6:
            BED_RELIEFS.append((round(_px, 3), round(_py, 3), 1.6))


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
    # each nut (corner radius 2.31) clears the glass edge (point-to-rectangle distance)
    for (x, y) in MOUNT_HOLES:
        dx = max(GLASS_X0 - x, 0, x - GLASS_X1)
        dy = max(GLASS_Y0 - y, 0, y - GLASS_Y1)
        assert math.hypot(dx, dy) >= 2.31 + 0.25, f"screw {(x, y)}: its nut is too close to the glass"
        # caps (flanges start above the column step, so the narrow radius applies)
        for (bx, by), d in ((BTN_A, BTN_AB_D), (BTN_B, BTN_AB_D), (BTN_MENU, BTN_MENU_D),
                             (BTN_SELECT, BTN_MENU_D)):
            assert math.hypot(x - bx, y - by) > COLUMN_R + d / 2 + 1.2 + 0.1, f"screw {(x, y)} hits a cap"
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
