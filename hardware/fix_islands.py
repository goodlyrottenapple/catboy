"""
Post-route: tie any ground-pour island that isn't connected to the main ground
back in with a via.  A via goes where its whole pad sits inside the stranded
island on one layer AND inside main-ground copper on the other layer, so it
can't violate clearance.  Repeats (refilling) until everything is connected.

  KICAD_PY fix_islands.py
"""

import math
import pathlib
from collections import defaultdict

import pcbnew

PCB = pathlib.Path(__file__).resolve().parent / "kicad" / "handheld.kicad_pcb"
R_VIA = 0.3
MARGIN = 0.05


def components(board, gnd):
    links = [q.GetPosition() for fp in board.GetFootprints() for q in fp.Pads()
             if q.GetNetCode() == gnd and q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    links += [t.GetPosition() for t in board.TracksInNet(gnd) if t.Type() == pcbnew.PCB_VIA_T]
    isl = {}
    for z in board.Zones():
        if z.GetNetCode() != gnd or z.GetIsRuleArea():
            continue
        L = z.GetLayer()
        polys = z.GetFilledPolysList(L)
        for i in range(polys.OutlineCount()):
            isl[(L, i)] = polys.Outline(i)
    parent = {k: k for k in isl}

    def f(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for p in links:
        hits = [k for k, o in isl.items() if o.PointInside(p)]
        for a in hits[1:]:
            parent[f(a)] = f(hits[0])
    # same-layer bridges: a ground track joins the islands its ends sit in, a
    # ground pad joins every island (on its layers) it touches
    def join(hits):
        for a in hits[1:]:
            parent[f(a)] = f(hits[0])
    for t in board.TracksInNet(gnd):
        if t.Type() != pcbnew.PCB_VIA_T:
            join([k for k, o in isl.items() if k[0] == t.GetLayer()
                  and (o.PointInside(t.GetStart()) or o.PointInside(t.GetEnd()))])
    for fp in board.GetFootprints():
        for q in fp.Pads():
            if q.GetNetCode() == gnd:
                join([k for k, o in isl.items() if q.IsOnLayer(k[0]) and o.PointInside(q.GetPosition())])
    comp = defaultdict(list)
    for k in isl:
        comp[f(k)].append(k)
    main = max(comp.values(), key=lambda ks: sum(abs(isl[k].Area()) for k in ks))
    return isl, main, [ks for ks in comp.values() if ks is not main]


def disk_inside(o, x, y):
    r = pcbnew.FromMM(R_VIA + MARGIN)
    pts = [(x, y)] + [(x + r * math.cos(a * math.pi / 6), y + r * math.sin(a * math.pi / 6)) for a in range(12)]
    return all(o.PointInside(pcbnew.VECTOR2I(int(px), int(py))) for px, py in pts)


def main():
    board = pcbnew.LoadBoard(str(PCB))
    gnd = board.FindNet("GND").GetNetCode()
    filler = pcbnew.ZONE_FILLER(board)
    for _ in range(4):
        filler.Fill(board.Zones())
        isl, main_ks, stranded = components(board, gnd)
        if not stranded:
            print("ground: all pour islands connected")
            break
        added = 0
        main_by_layer = defaultdict(list)
        for k in main_ks:
            main_by_layer[k[0]].append(isl[k])
        for ks in stranded:
            done = False
            for k in ks:
                o = isl[k]
                other = pcbnew.B_Cu if k[0] == pcbnew.F_Cu else pcbnew.F_Cu
                bb = o.BBox()
                step = pcbnew.FromMM(0.1)
                for y in range(bb.GetTop(), bb.GetBottom(), step):
                    for x in range(bb.GetLeft(), bb.GetRight(), step):
                        if disk_inside(o, x, y) and any(disk_inside(m, x, y) for m in main_by_layer[other]):
                            v = pcbnew.PCB_VIA(board)
                            v.SetPosition(pcbnew.VECTOR2I(x, y)); v.SetWidth(pcbnew.FromMM(2 * R_VIA))
                            v.SetDrill(pcbnew.FromMM(0.3)); v.SetNetCode(gnd); board.Add(v)
                            print(f"ground: stitched a stranded island at ({pcbnew.ToMM(x) - 100:.2f}, {pcbnew.ToMM(y) - 100:.2f})")
                            added += 1; done = True
                            break
                    if done:
                        break
                if done:
                    break
            if not done:
                bb = isl[ks[0]].BBox()
                print(f"ground: could not stitch island near ({pcbnew.ToMM(bb.Centre().x) - 100:.1f}, "
                      f"{pcbnew.ToMM(bb.Centre().y) - 100:.1f})")
        if not added:
            break
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB), board)


if __name__ == "__main__":
    main()
