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
    for z in list(board.Zones()):
        if z.GetIsRuleArea() and z.GetDoNotAllowFootprints() and not (
                z.GetDoNotAllowTracks() or z.GetDoNotAllowVias() or z.GetDoNotAllowZoneFills()):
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
    (K / "handheld.dsn").write_text(dsn)
    print("dsn", ok, f"(left {dropped} lower-back stitching vias out)")
elif sys.argv[1] == "import":
    # (run on a freshly generated board: its only "tracks" are the GND stitching vias)
    ok = pcbnew.ImportSpecctraSES(board, str(K / "handheld.ses"))
    print("ses imported:", ok)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB), board)
