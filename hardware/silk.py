"""
Tidy the back silkscreen of the routed board (run after routing; re-runnable).

* the cat on the bare lower back (make_cat.py);
* our own labels (ESP-12F, BATT with + / - over the connector's pins, RESET,
  the SWD pad names) are (re)placed here, at >= 0.8 mm text height;
* reference designators that those labels already name are hidden;
* footprint silkscreen that runs off the board edge is trimmed;
* all reference designators are hidden (the labels name what matters); the
  ESP-12F label sits inside the module's outline, so it only shows on boards
  built without the module.

  KICAD_PY silk.py
"""
import json
import pathlib

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
PCB = HERE / "kicad" / "handheld.kicad_pcb"
L = json.loads((HERE / "layout.json").read_text())
OX = OY = 100.0
H = 0.8                     # JLC minimum silkscreen text height
OWN = {"ESP-12F", "BATT", "SPK", "PWR", "+", "-", "RESET", "SWD", "CLK", "DIO", "GND"}
LEGACY = ("Wi-Fi:", "SWCLK SWDIO GND", "BATT ", "memlcd handheld", "RP2354 ")
OWN |= {"Merry Xmas!", "MERRY XMAS!"}
LOGO = json.loads((HERE / "lib" / "cat.json").read_text())    # the Category Labs cat (make_cat.py)
LOGO_H = 18.6               # mm: the size make_cat.py sized its strokes for
HIDE = {"U7", "SW8", "J3", "TP1", "TP2", "TP3"}

mmv = lambda v: pcbnew.ToMM(v)
V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))


def box(item, grow=0.0):
    bb = item.GetBoundingBox()
    return (mmv(bb.GetLeft()) - OX - grow, mmv(bb.GetTop()) - OY - grow,
            mmv(bb.GetRight()) - OX + grow, mmv(bb.GetBottom()) - OY + grow)


def hit(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def inside_board(bx, m=0.5):
    W, Ht, R = L["PCB_W"], L["PCB_H"], L["CORNER_R"]
    for x, y in ((bx[0], bx[1]), (bx[2], bx[1]), (bx[0], bx[3]), (bx[2], bx[3])):
        if not (m <= x <= W - m and m <= y <= Ht - m):
            return False
        cx, cy = min(max(x, R), W - R), min(max(y, R), Ht - R)
        if ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 > R - m:
            return False
    return True


def main():
    b = pcbnew.LoadBoard(str(PCB))
    # Gather everything first and remove things only at the very end: after a
    # Remove() the board's / footprints' lists hand back raw SWIG objects.
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    pads = {ref: list(f.Pads()) for ref, f in fps.items()}
    graphics = {ref: list(f.GraphicalItems()) for ref, f in fps.items()}
    # our previous labels (and the old generator ones) go
    old = [d for d in b.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.B_SilkS
           and (d.GetText() in OWN or d.GetText().startswith(LEGACY))]
    # ...and so does the previous copy of the logo (board-level silk polygons)
    old += [d for d in b.GetDrawings() if d.GetClass() == "PCB_SHAPE" and d.GetLayer() == pcbnew.B_SilkS
            and d.GetShape() == pcbnew.SHAPE_T_POLY]
    # footprint silkscreen that runs off the board edge (the USB-C outline) goes
    trim = [(fps[ref], g) for ref, gs in graphics.items() for g in gs
            if g.GetLayer() in (pcbnew.B_SilkS, pcbnew.F_SilkS) and g.GetClass() != "PCB_TEXT"
            and not inside_board(box(g), 0.3)]
    trimmed = {id(g) for _, g in trim}

    # obstacles: every pad and hole (+0.25), the FPC slot, the board outline
    obstacles = []
    for ref, ps in pads.items():
        for p in ps:
            if p.IsOnLayer(pcbnew.B_Cu) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                obstacles.append(box(p, 0.25))
    obstacles.append((L["SLOT_X0"] - 0.4, L["SLOT_Y0"] - 0.4, L["SLOT_X1"] + 0.4, L["SLOT_Y1"] + 0.4))
    texts = []                      # boxes of silkscreen text placed so far
    silk_art = [box(g, 0.1) for gs in graphics.values() for g in gs
                if g.GetLayer() == pcbnew.B_SilkS and g.GetClass() != "PCB_TEXT" and id(g) not in trimmed]

    def free(bx):
        return inside_board(bx) and not any(hit(bx, o) for o in obstacles + texts + silk_art)

    def label(s, x, y, size=H, must=True):
        t = pcbnew.PCB_TEXT(b)
        t.SetText(s); t.SetLayer(pcbnew.B_SilkS); t.SetMirrored(True)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        t.SetTextThickness(pcbnew.FromMM(size * 0.15)); t.SetPosition(V(x, y))
        b.Add(t)
        bx = box(t, 0.15)
        if not must and not free(bx):
            b.Remove(t); return False
        texts.append(bx)
        return True

    # 3. our labels
    u7 = fps["U7"]
    label("ESP-12F", L["WIFI_X0"] + L["WIFI_W"] / 2, L["WIFI_Y0"] + 14.0, 1.2)     # under the module's body: hidden once fitted
    for ref, name in (("J3", "BATT"), ("J4", "SPK")):          # wire pads: + / - outboard, name above
        jf = fps[ref]
        pin = {p.GetNumber(): p for p in pads[ref]}
        top = min(mmv(pin[n].GetBoundingBox().GetTop()) - OY for n in "12")
        vert = abs(pin["1"].GetPosition().x - pin["2"].GetPosition().x) < pcbnew.FromMM(0.1)
        for n, s in (("1", "+"), ("2", "-")):        # outboard of each pad (J3's 0.6 mm trunk runs above)
            bb = pin[n].GetBoundingBox()
            if vert:                                 # stacked pads: both signs on the -x side
                out = mmv(bb.GetLeft()) - OX - 1.1
            else:
                out = mmv(bb.GetLeft()) - OX - 1.1 if s == "+" else mmv(bb.GetRight()) - OX + 1.1
            label(s, out, mmv(pin[n].GetPosition().y) - OY, 1.2)
        bot = max(mmv(pin[n].GetBoundingBox().GetBottom()) - OY for n in "12")
        label(name, mmv(jf.GetPosition().x) - OX, top - 2.6 if ref == "J3" else bot + 1.2, 1.0)
    sw = fps["SW10"]                                 # power switch (hand-soldered, under the cover)
    label("PWR", mmv(sw.GetPosition().x) - OX + 4.6, mmv(sw.GetPosition().y) - OY - 2.0, 1.0)
    label("RESET", L["RUN_BTN"][0], L["RUN_BTN"][1] - 3.6, 0.9)          # above the switch
    for ref, s in (("TP1", "CLK"), ("TP2", "DIO"), ("TP3", "GND")):
        p = pads[ref][0]
        label(s, mmv(p.GetPosition().x) - OX, mmv(p.GetBoundingBox().GetBottom()) - OY + 0.75)
    tp = [mmv(fps[r].GetPosition().x) - OX for r in ("TP1", "TP2")]
    label("SWD", sum(tp) / 2, mmv(fps["TP1"].GetPosition().y) - OY - 1.7)

    # the cat, centred on the bare lower back between the cover and the lanyard
    # hole (mirrored so it reads correctly from the back)
    lx, ly = L["AXIS_X"], (L["HUMP_Y1"] + L["LANYARD"][1] - L["TOOL_D"] / 2) / 2
    for poly in LOGO["polys"]:
        sps = pcbnew.SHAPE_POLY_SET()
        def chain(pts):
            c = pcbnew.SHAPE_LINE_CHAIN()
            for x, y in pts:
                c.Append(pcbnew.FromMM(OX + lx - x * LOGO_H), pcbnew.FromMM(OY + ly + y * LOGO_H))
            c.SetClosed(True)
            return c
        sps.AddOutline(chain(poly["outline"]))
        for h in poly["holes"]:
            sps.AddHole(chain(h))
        sps.Fracture()
        sh = pcbnew.PCB_SHAPE(b); sh.SetShape(pcbnew.SHAPE_T_POLY); sh.SetLayer(pcbnew.B_SilkS)
        sh.SetPolyShape(sps); sh.SetFilled(True); sh.SetWidth(0)
        b.Add(sh)
    texts.append((lx - LOGO_H * LOGO["aspect"] / 2 - 0.3, ly - LOGO_H / 2 - 0.3,
                  lx + LOGO_H * LOGO["aspect"] / 2 + 0.3, ly + LOGO_H / 2 + 0.3))

    # 4. references: all hidden (clean look); the labels above name what matters
    for f in fps.values():
        f.Reference().SetVisible(False)
    for d in old:
        b.Remove(d)
    for f, g in trim:
        f.Remove(g)
    pcbnew.SaveBoard(str(PCB), b)
    print("silk: labels placed, references hidden")


if __name__ == "__main__":
    main()
