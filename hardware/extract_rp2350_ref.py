"""
One-off: lift the RP2350 core-regulator / decoupling / crystal block out of
Raspberry Pi's "Minimal" reference board (RPI-RP2350A-MINIMAL_R4-S1, KiCad)
into lib/rp2350_ref.json (geometry relative to the chip, front-side view) and
its footprints into lib/rpi.pretty.  gen_pcb.py re-creates the block mirrored
on the back of our board.  Raspberry Pi insist the regulator layout be copied
exactly, so it is.

  KICAD_PY extract_rp2350_ref.py path/to/RPI-RP2350A-MINIMAL_R4-S1.kicad_pcb
"""
import json, pathlib, sys
import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
b = pcbnew.LoadBoard(sys.argv[1])
u1 = [f for f in b.GetFootprints() if f.GetReference() == "U1"][0]
o = u1.GetPosition()
mm = pcbnew.ToMM
rel = lambda p: [round(mm(p.x - o.x), 4), round(mm(p.y - o.y), 4)]
BOX = 16.0
CLEAR_DATASHEET = True   # their footprints point at an internal drive
inbox = lambda r: abs(r[0]) <= BOX and abs(r[1]) <= BOX
NETS = {"+3V3": "3V3", "+1V1": "1V1", "GND": "GND", "/VREG_LX": "VREG_LX", "/VREG_AVDD": "VREG_AVDD",
        "/XIN": "XIN", "/XOUT": "XOUT", "Net-(C4-Pad1)": "XOUT_C", "Net-(U1-USB_DP)": "USB_DP_MCU",
        "Net-(U1-USB_DM)": "USB_DN_MCU", "/USB_D+": "USB_DP", "/USB_D-": "USB_DN"}
KEEP = {"U1", "L1", "C6", "C7", "C8", "C9", "C10", "C11", "C12", "C13", "C14", "C15", "C16", "C17", "C18",
        "R3", "R7", "R8", "R2", "C3", "C4", "X1"}
lib = HERE / "lib" / "rpi.pretty"
out = {"parts": {}, "tracks": [], "vias": [], "zones": []}
for f in b.GetFootprints():
    if f.GetReference() not in KEEP:
        continue
    name = f.GetFPID().GetLibItemName().wx_str()
    out["parts"][f.GetReference()] = dict(fp=name, value=f.GetValue(), pos=rel(f.GetPosition()),
                                          rot=f.GetOrientationDegrees(),
                                          pads={p.GetNumber(): NETS.get(p.GetNetname(), "") for p in f.Pads()})
    c = pcbnew.FOOTPRINT(f)
    c.SetOrientationDegrees(0); c.SetPosition(pcbnew.VECTOR2I(0, 0))
    c.SetReference("REF**"); c.SetValue(name)
    if CLEAR_DATASHEET and c.HasField("Datasheet"):
        c.GetField("Datasheet").SetText("")
    for p in c.Pads():
        p.SetNetCode(0)
    pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP).FootprintSave(str(lib), c)
for t in b.GetTracks():
    net = NETS.get(t.GetNetname())
    if net is None:
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        r = rel(t.GetPosition())
        if inbox(r):
            out["vias"].append(dict(pos=r, net=net, d=mm(t.GetWidth(pcbnew.F_Cu)), drill=mm(t.GetDrillValue())))
    else:
        s, e = rel(t.GetStart()), rel(t.GetEnd())
        if inbox(s) and inbox(e):
            out["tracks"].append(dict(a=s, b=e, w=mm(t.GetWidth()), layer=t.GetLayerName(), net=net))
# keep only tracks that actually join kept items: drop stubs that lead off to
# parts of the reference board we don't copy (USB connector, flash, LDO, ...)
kept_fps = [f for f in b.GetFootprints() if f.GetReference() in KEEP]
kept_zones = [z for z in b.Zones() if NETS.get(z.GetNetname()) and not z.GetIsRuleArea()
              and mm(z.GetBoundingBox().GetWidth()) <= 2 * BOX and inbox(rel(z.GetBoundingBox().Centre()))]
def P(xy): return pcbnew.VECTOR2I(int(o.x + pcbnew.FromMM(xy[0])), int(o.y + pcbnew.FromMM(xy[1])))
def anchored(pt, net, tracks, self_i):
    v = P(pt)
    for f in kept_fps:
        for pad in f.Pads():
            if NETS.get(pad.GetNetname()) == net and pad.HitTest(v):
                return True
    for via in out["vias"]:
        if via["net"] == net and abs(via["pos"][0] - pt[0]) < 0.3 and abs(via["pos"][1] - pt[1]) < 0.3:
            return True
    for z in kept_zones:
        if NETS[z.GetNetname()] == net and z.Outline().Contains(v):
            return True
    for i, t in enumerate(tracks):
        if i != self_i and t["net"] == net:
            for q in (t["a"], t["b"]):
                if abs(q[0] - pt[0]) < 0.01 and abs(q[1] - pt[1]) < 0.01:
                    return True
    return False
while True:
    keep_t = [t for i, t in enumerate(out["tracks"])
              if anchored(t["a"], t["net"], out["tracks"], i) and anchored(t["b"], t["net"], out["tracks"], i)]
    if len(keep_t) == len(out["tracks"]):
        break
    out["tracks"] = keep_t
# vias: those close round the chip (ground stitching next to the decoupling),
# plus any that a kept track lands on
ends = [(t["net"], q) for t in out["tracks"] for q in (t["a"], t["b"])]
out["vias"] = [v for v in out["vias"]
               if (abs(v["pos"][0]) <= 9.5 and abs(v["pos"][1]) <= 13.0)
               or any(n == v["net"] and abs(q[0] - v["pos"][0]) < 0.3 and abs(q[1] - v["pos"][1]) < 0.3 for n, q in ends)]
for z in b.Zones():
    net = NETS.get(z.GetNetname())
    bb = z.GetBoundingBox()
    if net is None or z.GetIsRuleArea() or mm(bb.GetWidth()) > 2 * BOX or not inbox(rel(bb.Centre())):
        continue
    ol = z.Outline()
    out["zones"].append(dict(net=net, layer=b.GetLayerName(z.GetLayer()), priority=z.GetAssignedPriority(),
                             clearance=mm(z.GetLocalClearance() or 0), min_w=mm(z.GetMinThickness()),
                             connection=int(z.GetPadConnection()), thermal_gap=mm(z.GetThermalReliefGap()),
                             spoke=mm(z.GetThermalReliefSpokeWidth()),
                             pts=[rel(ol.CVertex(i)) for i in range(ol.TotalVertices())]))
# GPIO escapes: Raspberry Pi fan every GPIO / SWD / RUN pin out on the chip's
# layer between the decoupling caps.  Keep those escapes (clipped ESC_BOX from
# the chip centre), keyed by pin number, so pins we use leave the same way and
# the router only has to carry on from the stub ends.
ESC_BOX = 9.0
def clip(a, b, m=ESC_BOX):
    """Liang-Barsky: the part of segment a-b inside |x|,|y| <= m (or None)"""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p_, q_ in ((-dx, a[0] + m), (dx, m - a[0]), (-dy, a[1] + m), (dy, m - a[1])):
        if p_ == 0:
            if q_ < 0:
                return None
            continue
        r = q_ / p_
        if p_ < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
    if t0 >= t1:
        return None
    return ([round(a[0] + t0 * dx, 4), round(a[1] + t0 * dy, 4)], [round(a[0] + t1 * dx, 4), round(a[1] + t1 * dy, 4)])
pin_of = {p.GetNetname(): p.GetNumber() for p in u1.Pads()}
out["escapes"] = {}
for t in b.GetTracks():
    n = t.GetNetname()
    if t.Type() == pcbnew.PCB_VIA_T or not (n.startswith("/GPIO") or n in ("/SWCLK", "/SWD", "/RUN")):
        continue
    c = clip(rel(t.GetStart()), rel(t.GetEnd()))
    if c and t.GetLayer() == pcbnew.F_Cu and abs(c[0][0] - c[1][0]) + abs(c[0][1] - c[1][1]) > 1e-3:
        out["escapes"].setdefault(pin_of[n], []).append(dict(a=c[0], b=c[1], w=mm(t.GetWidth())))
(HERE / "lib" / "rp2350_ref.json").write_text(json.dumps(out, indent=1))

# their footprints carry 3D models embedded in their board file; point them at
# KiCad's stock / our downloaded models instead, and drop the 0.25 mm via drills
# (JLC 2-layer minimum is 0.3)
MODELS = {"kicad-embed://generic_capc1005x50.step": "${KICAD10_3DMODEL_DIR}/Capacitor_SMD.3dshapes/C_0402_1005Metric.step",
          "kicad-embed://generic_resc1005x35.step": "${KICAD10_3DMODEL_DIR}/Resistor_SMD.3dshapes/R_0402_1005Metric.step",
          "kicad-embed://abracon_aota-b201610s3r3-101-t.step": "${KIPRJMOD}/../lib/lcsc.3dshapes/IND-SMD_L2.0-W1.6_AOTA-B201610S3R3-101-T.step",
          "kicad-embed://generic_xtalcc320x250x80-4.step": "${KIPRJMOD}/../lib/lcsc.3dshapes/CRYSTAL-SMD_4P-L3.2-W2.5-BL.step",
          "kicad-embed://rpi_rp2350a.step": "${KIPRJMOD}/../lib/lcsc.3dshapes/QFN-60_L7.0-W7.0-P0.40-TL-EP3.4.step",
          "(drill 0.25)": "(drill 0.3)"}
for f in lib.glob("*.kicad_mod"):
    txt = f.read_text()
    for a_, b_ in MODELS.items():
        txt = txt.replace(a_, b_)
    f.write_text(txt)
print({k: len(v) for k, v in out.items()})
print({r: (p["fp"], p["pos"], p["rot"]) for r, p in out["parts"].items()})
