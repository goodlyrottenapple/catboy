"""
Display-bed registration (layout.REG_*): a round NPTH hole and an oblong NPTH
slot aimed at it, milled through the PCB under the display bed.  Also JLC's
three 1.152 mm assembly tooling holes (layout.TOOL_*, LANYARD).  Added to the
*routed* board, so they can't disturb the autorouter: each goes at the most
open copper-free spot (both layers, outside every courtyard) within
REG_SEARCH of its target.  The chosen positions go to case/reg_slots.scad so
the bed's pegs always match the board.  Run after `route.py import`, before
fix_islands.py (which refills the pours).

  KICAD_PY add_slots.py
"""
import json
import math
import pathlib

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
PCB = HERE / "kicad" / "handheld.kicad_pcb"
SCAD = HERE.parent / "case" / "reg_slots.scad"
L = json.loads((HERE / "layout.json").read_text())
V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(100 + x), pcbnew.FromMM(100 + y))
CLEAR = 0.4             # hole edge to any copper (JLC hole-to-copper >= 0.3)
STEP = 0.25


def main():
    b = pcbnew.LoadBoard(str(PCB))
    fps = list(b.GetFootprints())
    old = [f for f in fps if f.GetReference().startswith(("REG", "TH", "CP"))]
    keep = [f for f in fps if f not in old]
    copper = {lay: [o for o in [p for f in keep for p in f.Pads()] + list(b.GetTracks()) if o.IsOnLayer(lay)]
              for lay in (pcbnew.F_Cu, pcbnew.B_Cu)}
    shapes = {lay: [o.GetEffectiveShape(lay) for o in objs] for lay, objs in copper.items()}
    zones = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() != "GND"]
    crt = [c for f in keep for c in (f.GetCourtyard(pcbnew.F_CrtYd), f.GetCourtyard(pcbnew.B_CrtYd))
           if c.OutlineCount() and not f.GetReference().startswith("H")]   # mount holes: their courtyard is the screw head
    gx0, gy0 = L["GLASS_X0"] + 3.0, L["GLASS_Y0"] + 3.0          # well inside the bed
    gx1, gy1 = L["GLASS_X0"] + L["GLASS_W"] - 3.0, L["GLASS_Y0"] + L["GLASS_H"] - 3.0

    def shape(x, y, ang):
        if ang is None:
            return pcbnew.SHAPE_CIRCLE(V(x, y), pcbnew.FromMM(L["REG_HOLE_D"] / 2)), L["REG_HOLE_D"] / 2
        d = (L["REG_SLOT_L"] - L["REG_SLOT_W"]) / 2
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        return (pcbnew.SHAPE_SEGMENT(V(x - c * d, y - s * d), V(x + c * d, y + s * d), pcbnew.FromMM(L["REG_SLOT_W"])),
                L["REG_SLOT_L"] / 2)

    def clear(x, y, ang, margin=0.0):
        sh, r = shape(x, y, ang)
        if not (gx0 + r <= x <= gx1 - r and gy0 + r <= y <= gy1 - r):
            return False
        cl = pcbnew.FromMM(CLEAR + margin)
        for lay, ss in shapes.items():
            if any(s.Collide(sh, cl) for s in ss):
                return False
            if any(z.IsOnLayer(lay) and z.Outline().Collide(sh, cl) for z in zones):
                return False
        return not any(c.Collide(sh, 0) for c in crt)

    def pick(tx, ty, ang_of):
        """the clear spot with the most extra clearance, nearest the target"""
        best = None
        n = int(L["REG_SEARCH"] / STEP)
        cands = sorted(((tx + i * STEP, ty + j * STEP) for i in range(-n, n + 1) for j in range(-n, n + 1)),
                       key=lambda p: math.hypot(p[0] - tx, p[1] - ty))
        for m in (1.0, 0.6, 0.3, 0.0):            # extra clearance, most generous first
            for x, y in cands:
                if clear(x, y, ang_of(x, y), m):
                    return round(x, 2), round(y, 2), m
        raise SystemExit(f"no clear spot for a registration feature near {(tx, ty)}: move REG_TARGETS")

    hx, hy, hm = pick(*L["REG_TARGETS"][0], lambda x, y: None)
    aim = lambda x, y: math.degrees(math.atan2(y - hy, x - hx))      # slot along the line to the hole
    sx, sy, sm = pick(*L["REG_TARGETS"][1], aim)
    sa = round(aim(sx, sy), 2)

    # --- JLC tooling holes (layout.TOOL_*): two hidden under the back cover, one
    # the lanyard hole at the bottom centre.  Kept clear of copper, courtyards
    # and the registration features just chosen.
    tr = L["TOOL_D"] / 2
    W, H, R = L["PCB_W"], L["PCB_H"], L["CORNER_R"]
    taken = [(hx, hy, L["REG_HOLE_D"] / 2), (sx, sy, L["REG_SLOT_L"] / 2)]

    def in_outline(x, y, m, y1=None):
        y1 = H if y1 is None else y1
        if not (m <= x <= W - m and m <= y <= y1 - m):
            return False
        cx, cy = min(max(x, R), W - R), min(max(y, R), y1 - R)
        return math.hypot(x - cx, y - cy) <= R - m

    def tool_clear(x, y, margin, rad=None):
        rad = tr if rad is None else rad
        sh = pcbnew.SHAPE_CIRCLE(V(x, y), pcbnew.FromMM(rad))
        cl = pcbnew.FromMM(CLEAR + margin)
        if any(math.hypot(x - a, y - c) < r + rad + 0.5 for a, c, r in taken):
            return False
        for lay, ss in shapes.items():
            if any(s.Collide(sh, cl) for s in ss):
                return False
            if any(z.IsOnLayer(lay) and z.Outline().Collide(sh, cl) for z in zones):
                return False
        return not any(c.Collide(sh, 0) for c in crt)

    tools = []
    for tx, ty in L["TOOL_TARGETS"]:
        n = int(L["TOOL_SEARCH"] / STEP)
        cands = sorted(((tx + i * STEP, ty + j * STEP) for i in range(-n, n + 1) for j in range(-n, n + 1)),
                       key=lambda p: math.hypot(p[0] - tx, p[1] - ty))
        cands = [(x, y) for x, y in cands if in_outline(x, y, tr + 1.0, L["HUMP_Y1"])]   # hidden: under the cover
        for m in (0.6, 0.3, 0.0):
            hitp = next(((x, y) for x, y in cands if tool_clear(x, y, m)), None)
            if hitp:
                break
        if not hitp:
            raise SystemExit(f"no clear spot for a tooling hole near {(tx, ty)}: move TOOL_TARGETS")
        tools.append((round(hitp[0], 2), round(hitp[1], 2)))
        taken.append((*tools[-1], tr))
    lx, ly = L["LANYARD"]
    if not (in_outline(lx, ly, tr + 1.0) and tool_clear(lx, ly, 0.0)):
        raise SystemExit(f"the lanyard / tooling hole at {(lx, ly)} is not clear of copper")
    tools.append((lx, ly))
    # --- case registration (layout.CASE_PEG_*): the front shell pegs into TH1/TH2;
    # the cover's two holes go straight below them (same x), copper-free, their
    # posts clear of every back-side courtyard, inside the cover's footprint
    cr = (L["CASE_PEG_D"] + 2 * L["REG_PEG_CLEAR"]) / 2
    pr = L["CASE_POST_R"] + 0.2
    cp_front, cp_cover = tools[:2], []
    for x, _ in cp_front:
        n = int(L["CASE_PEG_SEARCH"] / STEP)
        ys = sorted((L["CASE_PEG_Y"] + k * STEP for k in range(-n, n + 1)), key=lambda y: abs(y - L["CASE_PEG_Y"]))
        def ok(y, m):
            if not in_outline(x, y, cr + L["HUMP_SKIN"], L["HUMP_Y1"]):
                return False
            if not tool_clear(x, y, m, cr):
                return False
            post = pcbnew.SHAPE_CIRCLE(V(x, y), pcbnew.FromMM(pr))
            return not any(c.Collide(post, 0) for c in crt)
        y = next((y for m in (0.6, 0.3, 0.0) for y in ys if ok(y, m)), None)
        if y is None:
            raise SystemExit(f"no room for the cover's registration hole below {(x, cp_front[0][1])}")
        cp_cover.append((x, round(y, 2))); taken.append((x, y, cr))

    for f in old:
        b.Remove(f)
    for ref, (x, y, ang) in (("REG1", (hx, hy, None)), ("REG2", (sx, sy, sa))):
        fp = pcbnew.FOOTPRINT(b)
        fp.SetReference(ref); fp.SetValue("REG")
        fp.SetBoardOnly(True); fp.SetExcludedFromBOM(True); fp.SetExcludedFromPosFiles(True)
        fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        if ang is None:
            sz = pcbnew.VECTOR2I(pcbnew.FromMM(L["REG_HOLE_D"]), pcbnew.FromMM(L["REG_HOLE_D"]))
            pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        else:
            sz = pcbnew.VECTOR2I(pcbnew.FromMM(L["REG_SLOT_L"]), pcbnew.FromMM(L["REG_SLOT_W"]))
            pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_OVAL)
            pad.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_OBLONG)
        pad.SetDrillSize(sz); pad.SetSize(pcbnew.F_Cu, sz)
        pad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
        fp.Add(pad)
        b.Add(fp)
        fp.SetPosition(V(x, y))
        if ang is not None:
            fp.SetOrientationDegrees(-ang)          # KiCad angles are counter-clockwise, y is down
    for i, (x, y) in enumerate(cp_cover):
        fp = pcbnew.FOOTPRINT(b)
        fp.SetReference(f"CP{i + 1}"); fp.SetValue("CASE_PEG")
        fp.SetBoardOnly(True); fp.SetExcludedFromBOM(True); fp.SetExcludedFromPosFiles(True)
        fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        sz = pcbnew.VECTOR2I(pcbnew.FromMM(2 * cr), pcbnew.FromMM(2 * cr))
        pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetDrillSize(sz); pad.SetSize(pcbnew.F_Cu, sz)
        pad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
        fp.Add(pad)
        b.Add(fp)
        fp.SetPosition(V(x, y))
    for i, (x, y) in enumerate(tools):
        fp = pcbnew.FOOTPRINT(b)
        fp.SetReference(f"TH{i + 1}"); fp.SetValue("TOOLING")
        fp.SetBoardOnly(True); fp.SetExcludedFromBOM(True); fp.SetExcludedFromPosFiles(True)
        fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        sz = pcbnew.VECTOR2I(pcbnew.FromMM(L["TOOL_D"]), pcbnew.FromMM(L["TOOL_D"]))
        pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetDrillSize(sz); pad.SetSize(pcbnew.F_Cu, sz)
        pad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
        pad.SetLocalSolderMaskMargin(pcbnew.FromMM(L["TOOL_MASK"]))
        fp.Add(pad)
        b.Add(fp)
        fp.SetPosition(V(x, y))
    pcbnew.SaveBoard(str(PCB), b)
    SCAD.write_text("// GENERATED by hardware/add_slots.py from the routed board -- do not edit\n"
                    f"REG_HOLE = [{hx}, {hy}];\nREG_SLOT = [{sx}, {sy}, {sa}];   // centre x, y; angle (deg, board coords)\n"
                    f"CASE_PEGS_FRONT = {[list(p) for p in cp_front]};   // front-shell pegs, in the tooling holes TH1/TH2 (board coords)\n"
                    f"CASE_PEGS_COVER = {[list(p) for p in cp_cover]};   // cover pegs, straight below them\n")
    print(f"registration: hole at ({hx}, {hy}) +{hm} mm, slot at ({sx}, {sy}) {sa} deg +{sm} mm, "
          f"{math.hypot(sx - hx, sy - hy):.1f} mm apart")
    print("case pegs: front " + ", ".join(map(str, cp_front)) + "; cover " + ", ".join(map(str, cp_cover)))
    print("tooling holes (1.152 NPTH): " + ", ".join(f"({x}, {y})" for x, y in tools))


if __name__ == "__main__":
    main()
