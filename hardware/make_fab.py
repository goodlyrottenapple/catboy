"""
Produce JLCPCB upload files in hardware/fab/:
  handheld_gerbers.zip   -> PCB order
  handheld_bom.csv       -> assembly BOM   (Comment, Designator, Footprint, LCSC Part #)
  handheld_cpl.csv       -> assembly CPL   (Designator, Mid X, Mid Y, Layer, Rotation)
Hand-soldered parts (front buttons, FPC connector, battery connector, test pads)
are left out of BOM/CPL.  *_nowifi.csv: the same without the ESP-12F module.
Plain Python 3; calls kicad-cli.
"""

import csv
import pathlib
import shutil
import subprocess
import zipfile
from collections import defaultdict

import circuit

HERE = pathlib.Path(__file__).resolve().parent
PCB = HERE / "kicad" / "handheld.kicad_pcb"
FAB = HERE / "fab"
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
WIFI = {"U7"}
# parts whose footprint's pin 1 sits differently from JLC's model of the part
# (found in JLC's placement render): KiCad's own SOT-23 footprint vs JLC's SOT-23,
# and the AOTA inductor (its pin-1 dot must sit on our pad 1 = 1V1, Raspberry Pi's
# regulator layout depends on the winding direction)
JLC_ROT_FIX = {"Q1": 180, "Q2": 180, "Q3": 180, "L1": 180}            # the ESP-12F (its few basic support parts stay on every board)


def run(*args):
    subprocess.run([CLI, *args], check=True, capture_output=True)


def main():
    if FAB.exists():
        shutil.rmtree(FAB)
    g = FAB / "gerbers"
    g.mkdir(parents=True)
    run("pcb", "export", "gerbers", "--output", str(g) + "/",
        "--layers", "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts",
        "--subtract-soldermask", "--no-x2", "--use-drill-file-origin", str(PCB))
    run("pcb", "export", "drill", "--output", str(g) + "/", "--format", "excellon",
        "--excellon-separate-th", "--excellon-units", "mm", "--drill-origin", "absolute",
        "--generate-map", "--map-format", "gerberx2", str(PCB))
    with zipfile.ZipFile(FAB / "handheld_gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(g.iterdir()):
            z.write(f, f.name)

    # BOM + CPL, twice: with the Wi-Fi module, and without it (boards that get
    # the ESP-12F hand-soldered later, or never)
    run("pcb", "export", "pos", "--output", str(FAB / "pos.csv"), "--format", "csv", "--units", "mm",
        "--side", "both", "--use-drill-file-origin", str(PCB))
    pos = list(csv.DictReader(open(FAB / "pos.csv")))
    (FAB / "pos.csv").unlink()
    for suffix, skip in (("", set()), ("_nowifi", WIFI)):
        parts = [p for p in circuit.PARTS if not p["hand"] and p["lcsc"] and p["ref"] not in skip]
        # one line per LCSC part: JLC matches lines by part number, and a part
        # number on two lines (same part, different footprint names) leaves one
        # of them with a quantity of 0
        groups = defaultdict(list)
        first = {}
        for p in parts:
            groups[p["lcsc"]].append(p["ref"])
            first.setdefault(p["lcsc"], p)
        with open(FAB / f"handheld_bom{suffix}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
            for lcsc, refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
                refs = sorted(refs, key=lambda r: (r.rstrip("0123456789"), int(r.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))))
                w.writerow([first[lcsc]["value"], ",".join(refs), first[lcsc]["fp"], lcsc])
        keep = {p["ref"] for p in parts}
        with open(FAB / f"handheld_cpl{suffix}.csv", "w", newline="") as o:
            w = csv.writer(o)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for r in pos:
                if r["Ref"] in keep:
                    rot = float(r["Rot"])
                    if r["Side"] != "top":
                        # JLC reads bottom-side rotations mirrored relative to KiCad's
                        # position file: 90/270 are unchanged, 0 and 180 swap (checked
                        # against JLC's placement render: every 0/180 part was 180 off)
                        rot = 180.0 - rot
                    rot = (rot + JLC_ROT_FIX.get(r["Ref"], 0)) % 360
                    w.writerow([r["Ref"], f'{float(r["PosX"]):.3f}mm', f'{float(r["PosY"]):.3f}mm',
                                "Top" if r["Side"] == "top" else "Bottom", f'{rot:.1f}'])
                    keep.discard(r["Ref"])
        if keep:
            print("WARNING: not in the position file:", sorted(keep))
        print(f"  bom{suffix}: {len(groups)} lines, {len(parts)} placed parts")
    print(f"fab files in {FAB}")


if __name__ == "__main__":
    main()
