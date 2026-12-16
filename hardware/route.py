"""
Auto-route kicad/handheld.kicad_pcb with Freerouting, then refill the zones.

  KICAD_PY route.py export   -> kicad/handheld.dsn
  (run freerouting on it)    -> kicad/handheld.ses
  KICAD_PY route.py import   -> tracks into the .kicad_pcb, zones filled
"""

import pathlib
import sys

import pcbnew

K = pathlib.Path(__file__).resolve().parent / "kicad"
PCB = K / "handheld.kicad_pcb"

board = pcbnew.LoadBoard(str(PCB))
if sys.argv[1] == "export":
    # Specctra has no "parts only" keep-out: KiCad would export the battery's
    # footprint keep-out as a full copper keep-out and Freerouting would refuse
    # to route under the battery.  Leave such areas out of the export (the
    # saved board keeps them).
    #
    # The board-sized GND pours: Freerouting 2.5 treats any layer with a pour
    # over 30 % of the board as a plane layer, which hurts routing on both of our
    # layers.  GND isn't routed anyway (it comes from these pours, refilled after
    # import), so leave them out of the export too.
    #
    # (decide on every zone first, then remove: after a Remove() the zone list
    # hands back raw SWIG objects)
    bw = board.GetBoardEdgesBoundingBox().GetWidth()
    drop = []
    for z in board.Zones():
        footprint_only = z.GetIsRuleArea() and z.GetDoNotAllowFootprints() and not (
            z.GetDoNotAllowTracks() or z.GetDoNotAllowVias() or z.GetDoNotAllowZoneFills())
        big_gnd = not z.GetIsRuleArea() and z.GetNetname() == "GND" and z.GetBoundingBox().GetWidth() > 0.8 * bw
        if footprint_only or big_gnd:
            drop.append(z)
    for z in drop:
        board.Remove(z)
    ok = pcbnew.ExportSpecctraDSN(board, str(K / "handheld.dsn"))
    # GND stitching vias in the bare lower back sit inside the tracks-only
    # keep-out, which Freerouting also treats as a via keep-out and reports as
    # violations.  GND isn't auto-routed and Freerouting won't add vias there,
    # so drop them from the DSN (the board keeps them).  DSN units: um, y negated.
    import json, re
    hump_y1 = json.loads((K.parent / "layout.json").read_text())["HUMP_Y1"]
    limit = -(100.0 + hump_y1) * 1000
    dsn = (K / "handheld.dsn").read_text()
    pat = re.compile(r'^\s*\(via "[^"]+"\s+(-?[\d.]+)\s+(-?[\d.]+)\s+\(net GND\).*\n', re.M)
    dropped = len([m for m in pat.finditer(dsn) if float(m[2]) < limit])
    dsn = pat.sub(lambda m: "" if float(m[2]) < limit else m[0], dsn)
    # The RP2354's reference copper (regulator zones, the 1V1/3V3 rings under the
    # chip, the crystal's ground island) is already complete.  Freerouting
    # doesn't treat other nets' zones as obstacles and would happily run tracks
    # through them, cutting them up, so fence those areas off for the router
    # only (the board keeps no such rule).
    L = json.loads((K.parent / "layout.json").read_text())
    ref = json.loads((K.parent / "lib" / "rp2350_ref.json").read_text())
    rx, ry = L["RP_C"]
    um = lambda x, y: f"{round((100.0 + rx - x) * 1000)} {round(-(100.0 + ry + y) * 1000)}"   # mirrored onto the back
    polys = [z["pts"] for z in ref["zones"] if z["layer"] == "F.Cu"]
    polys.append([(-2.95, -2.95), (2.95, -2.95), (2.95, 2.95), (-2.95, 2.95)])          # under the chip
    keep = "".join(f'    (keepout "" (polygon B.Cu 0 {" ".join(um(x, y) for x, y in p)} {um(*p[0])}))\n'
                   for p in polys)
    j = dsn.index("    (keepout", dsn.index("(structure"))        # after the layer definitions
    dsn = dsn[:j] + keep + dsn[j:]
    # The USB-C's VBUS and GND pads are 0.7 mm wide on 0.8 mm centres (0.1 mm
    # gaps, allowed for this part by handheld.kicad_dru).  Freerouting sees that
    # as an unfixable clash and then won't route VBUS at all, so give it 0.5 mm
    # wide copies of those four pads (same centres) -- router only.
    wide = "Rect[T]Pad_700.000000x1400.000000_um"
    narrow = "Rect[T]Pad_500.000000x1400.000000_um"
    i = dsn.index(f"(padstack {wide}")
    j = dsn.index("\n    (padstack", i + 10)
    dsn = dsn[:j] + dsn[i - 4:j].replace(wide, narrow).replace("-350 -700 350 700", "-250 -700 250 700") + dsn[j:]
    for pin in ("A1B12", "A4B9", "B1A12", "B4A9"):
        dsn = dsn.replace(f"(pin {wide} {pin} ", f"(pin {narrow} {pin} ")
    (K / "handheld.dsn").write_text(dsn)
    print("dsn", ok, f"(left {dropped} lower-back stitching vias out, {len(polys)} router keep-outs round the RP2354)")
elif sys.argv[1] == "import":
    # (run on a freshly generated board: its only "tracks" are the GND stitching vias)
    ok = pcbnew.ImportSpecctraSES(board, str(K / "handheld.ses"))
    print("ses imported:", ok)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB), board)
