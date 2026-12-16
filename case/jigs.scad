// Soldering jigs for the eight front tact switches (Omron B3FS-1000P: 6.0 x 6.3
// body, cover top 2.74 above the board, 3 x 3 plunger, pads at x +-3.95 /
// y +-2.25, 1.6 x 1.4).  A jig is a plate over the control area, located by
// pegs in the four lower mounting holes and clamped to the board.  For each of its
// switches it has a pocket that locates the body and presses it flat (ceiling
// just under the cover top, plunger free) and an open, flared window over the
// two pads on one side: tack those, take the jig off, solder the other two.
// The switches are split between two jigs so neighbours (the D-pad is a 7 mm
// diamond) never share a plate; each jig clears the other's switches, so they
// work in either order.  Print top face down (as exported).
//
//   openscad -o stl/switch_jig_1.stl -D 'part="jig1"' jigs.scad   (and jig2)
include <layout.scad>
$fn = 40;

BODY      = [6.0, 6.3];   // switch body, x (pad sides) by y
COVER_Z   = 2.74;         // cover top above the board
CEIL      = 2.70;         // pocket ceiling: a little under the cover, so it presses
TOP_T     = 1.6;          // plate above the pockets
PLATE_T   = CEIL + TOP_T;
CLR       = 0.15;         // body to pocket wall
PLUNGER   = 3.0 + 0.8;    // hole round the plunger
PAD_X     = [3.15, 4.75]; // pad extent from the switch centre (x), both sides
PAD_Y     = 2.95;         // pad extent from the centre (y)
TERM_Z    = 1.2;          // relief over terminals and pads on the held side
HEAT_GAP  = 1.8;          // plastic kept this far from the exposed pads
FLARE     = 2.0;          // the solder window widens by this much per side at the top
OTHER_CLR = 0.4;          // round the other jig's (already soldered) switches
Y0        = HUMP_Y1 - 7;  // plate top edge (clear of the display, 54.6)
PEG_D     = MOUNT_HOLE_D - 0.2;   // 2.2 in the 2.4 mm mounting holes
PEG_L     = PCB_T - 0.2;          // stops short of the board's back, clear of the clamp
PEG_TIP   = 0.4;                  // lead-in chamfer

// switch: [name, centre, side of the window: +1 right pads, -1 left pads]
SW = [
    ["UP",     [19.784, 64.294], +1], ["DOWN",  [19.784, 78.294], +1],
    ["SELECT", [37.784, 60.794], -1], ["A",     [73.784, 67.794], +1],
    ["LEFT",   [12.784, 71.294], -1], ["RIGHT", [26.784, 71.294], +1],
    ["MENU",   [49.784, 60.794], +1], ["B",     [61.784, 74.794], -1],
];
JIG = [[0, 1, 2, 3], [4, 5, 6, 7]];
HOLES = [MOUNT_HOLES[2], MOUNT_HOLES[3], MOUNT_HOLES[4], MOUNT_HOLES[5]];

function P(x, y) = [x, -y];       // board (y down) -> model (y up), as enclosure.scad

module rrect(x, y, w, h, r) { translate([x + r, y + r]) offset(r = r) square([w - 2 * r, h - 2 * r]); }
module box(x0, x1, y0, y1, z0, z1) { translate([x0, y0, z0]) cube([x1 - x0, y1 - y0, z1 - z0]); }

module outline2d() {             // the board, from the plate's top edge down
    intersection() {
        translate([0, -PCB_H]) rrect(0, 0, PCB_W, PCB_H, CORNER_R);
        translate([0, -PCB_H]) square([PCB_W, PCB_H - Y0]);
    }
}

// cut-outs for switch i held by this jig (in switch-local coordinates, y board-down)
module held(side) {
    bx = BODY[0] / 2 + CLR;
    by = BODY[1] / 2 + CLR;
    box(-bx, bx, -by, by, -1, CEIL);                                     // body pocket
    translate([0, 0, -1]) linear_extrude(PLATE_T + 2) square(PLUNGER, center = true);
    for (s = [-1, 1])                                                    // terminals + pads, both sides
        box(s > 0 ? PAD_X[0] - 0.7 : -PAD_X[1] - 0.3, s > 0 ? PAD_X[1] + 0.3 : -PAD_X[0] + 0.7,
            -PAD_Y - 0.3, PAD_Y + 0.3, -1, TERM_Z);
    // solder window over the pads on `side`, flared towards the top
    x0 = BODY[0] / 2 + CLR;
    x1 = PAD_X[1] + HEAT_GAP;
    y = PAD_Y + HEAT_GAP;
    mirror([side < 0 ? 1 : 0, 0, 0]) hull() {
        box(x0, x1, -y, y, -1, 0.01);
        box(x0, x1 + FLARE, -y - FLARE, y + FLARE, PLATE_T, PLATE_T + 1);
    }
}

module other() {                  // a switch soldered with the other jig: keep well clear
    x = PAD_X[1] + OTHER_CLR;
    y = BODY[1] / 2 + OTHER_CLR;
    box(-x, x, -y, y, -1, PLATE_T + 1);
}

module jig(k) {
    for (h = HOLES) translate(concat(P(h[0], h[1]), [0])) mirror([0, 0, 1]) {   // pegs, down into the holes
        cylinder(d = PEG_D, h = PEG_L - PEG_TIP);
        translate([0, 0, PEG_L - PEG_TIP]) cylinder(d1 = PEG_D, d2 = PEG_D - 2 * PEG_TIP, h = PEG_TIP);
    }
    difference() {
        linear_extrude(PLATE_T) outline2d();
        for (i = [0 : len(SW) - 1]) {
            c = SW[i][1];
            translate(concat(P(c[0], c[1]), [0])) mirror([0, 1, 0])
                if (len(search(i, JIG[k])) > 0) held(SW[i][2]); else other();
        }
        // jig number, engraved on top
        translate(concat(P(PCB_W / 2, PCB_H - 6), [PLATE_T - 0.6]))
            linear_extrude(1) text(str(k + 1), size = 4, halign = "center", valign = "center");
    }
}

// a switch body, for checking the fit: part="fit1" / "fit2"
module switch_model() {
    color("silver") box(-BODY[0] / 2, BODY[0] / 2, -BODY[1] / 2, BODY[1] / 2, 0, COVER_Z);
    color("black") translate([0, 0, COVER_Z]) linear_extrude(0.45) square(3.0, center = true);
    color("gold") for (s = [-1, 1]) box(s > 0 ? 2.45 : -4.0, s > 0 ? 4.0 : -2.45, -2.6, 2.6, 0, 0.73);
}

// the board (top face at z = 0) with its holes, for the assembly views
module board() {
    difference() {
        translate([0, -PCB_H, -PCB_T]) linear_extrude(PCB_T) rrect(0, 0, PCB_W, PCB_H, CORNER_R);
        for (h = MOUNT_HOLES) translate(concat(P(h[0], h[1]), [-PCB_T - 1])) cylinder(d = MOUNT_HOLE_D, h = PCB_T + 2);
    }
    for (i = [0 : len(SW) - 1]) translate(concat(P(SW[i][1][0], SW[i][1][1]), [0]))   // pads
        for (sx = [-1, 1], sy = [-1, 1]) box(sx * 3.95 - 0.8, sx * 3.95 + 0.8, sy * 2.25 - 0.7, sy * 2.25 + 0.7, 0, 0.05);
}

// assembly views of jig k (0/1) with its four switches: lift = jig raised by
// this much (exploded); cut = cut away everything in front of the D-pad's
// vertical centre line (x = 19.784), through UP and DOWN
module assembly(k, lift = 0, cut = false) {
    intersection() {
        union() {
            board();
            for (i = JIG[k]) translate(concat(P(SW[i][1][0], SW[i][1][1]), [0])) switch_model();
            translate([0, 0, lift]) jig(k);
        }
        if (cut) translate([SW[0][1][0], -200, -50]) cube([400, 400, 100]);
    }
}

part = "jig1";
if (part == "jig1")      translate([0, 0, PLATE_T]) rotate([180, 0, 0]) jig(0);   // top face down
else if (part == "jig2") translate([0, 0, PLATE_T]) rotate([180, 0, 0]) jig(1);
else if (part == "asm1")      assembly(0);
else if (part == "asm1_lift") assembly(0, lift = 12);
else if (part == "asm1_cut")  assembly(0, cut = true);
else if (part == "fit1" || part == "fit2") {
    k = part == "fit1" ? 0 : 1;
    color("tan", 0.6) jig(k);
    for (i = JIG[k]) translate(concat(P(SW[i][1][0], SW[i][1][1]), [0])) switch_model();
}
