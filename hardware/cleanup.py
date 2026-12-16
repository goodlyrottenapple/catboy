"""
Post-route cleanup: delete vias that KiCad's DRC reports as dangling (a ground
stitching via boxed in by tracks, or a pre-placed via the router didn't use),
then refill.  Edits the .kicad_pcb text by item UUID; DRC via kicad-cli.

  python3 cleanup.py
"""
import json
import pathlib
import re
import subprocess

K = pathlib.Path(__file__).resolve().parent / "kicad"
PCB = K / "handheld.kicad_pcb"
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def drc():
    out = K / "drc_cleanup.json"
    subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "--format", "json", "-o", str(out),
                    str(PCB)], check=True, capture_output=True)
    return json.loads(out.read_text())["violations"]


for _ in range(6):
    # vias only: removing dangling *tracks* cascades (each removal leaves the
    # next segment dangling) and once ate a whole pre-routed trunk
    viol = drc()
    ids = {i["uuid"] for v in viol if v["type"] == "via_dangling" for i in v["items"]}
    if _ == 0:      # plus tiny leftover stubs (< 0.5 mm), once only so it can't cascade
        ids |= {i["uuid"] for v in viol if v["type"] == "track_dangling" for i in v["items"]
                if float(i["description"].split("length ")[1].split(" mm")[0]) < 0.5}
    if not ids:
        break
    src = PCB.read_text()
    n = 0
    for u in ids:
        # a top-level (segment ...) / (via ...) block containing this uuid
        pat = re.compile(r'\n\t\((?:segment|via|arc)\n(?:\t\t[^\n]*\n)*?\t\t\(uuid "%s"\)\n(?:\t\t[^\n]*\n)*?\t\)' % re.escape(u))
        src, k = pat.subn("", src, count=1)
        n += k
    PCB.write_text(src)
    print(f"cleanup: removed {n} dangling via(s)/track segment(s)")
