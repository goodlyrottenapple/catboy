"""
Produce JLCPCB upload files in hardware/fab/:
  handheld_gerbers.zip   -> PCB order
  handheld_bom.csv       -> assembly BOM   (Comment, Designator, Footprint, LCSC Part #)
  handheld_cpl.csv       -> assembly CPL   (Designator, Mid X, Mid Y, Layer, Rotation)
Hand-soldered parts (front buttons, test pads) are left out of BOM/CPL.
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

    # BOM, grouped by LCSC part
    parts = [p for p in circuit.PARTS if not p["hand"] and p["lcsc"]]
    groups = defaultdict(list)
    for p in parts:
        groups[(p["value"], p["fp"], p["lcsc"])].append(p["ref"])
    with open(FAB / "handheld_bom.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (value, fp, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
            w.writerow([value, ",".join(sorted(refs, key=lambda r: (r.rstrip("0123456789"), int(r.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))))), fp, lcsc])

    # CPL from KiCad's position export (component centres, board origin = page origin)
    pos = FAB / "pos.csv"
    run("pcb", "export", "pos", "--output", str(pos), "--format", "csv", "--units", "mm",
        "--side", "both", "--use-drill-file-origin", str(PCB))
    keep = {p["ref"] for p in parts}
    with open(pos) as f, open(FAB / "handheld_cpl.csv", "w", newline="") as o:
        w = csv.writer(o)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in csv.DictReader(f):
            if r["Ref"] in keep:
                w.writerow([r["Ref"], f'{float(r["PosX"]):.3f}mm', f'{float(r["PosY"]):.3f}mm',
                            "Top" if r["Side"] == "top" else "Bottom", f'{float(r["Rot"]):.1f}'])
                keep.discard(r["Ref"])
    pos.unlink()
    if keep:
        print("WARNING: not in the position file:", sorted(keep))
    print(f"fab files in {FAB}: {len(groups)} BOM lines, {len(parts)} placed parts")


if __name__ == "__main__":
    main()
