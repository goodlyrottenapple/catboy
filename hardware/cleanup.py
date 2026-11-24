"""
Post-route cleanup: delete vias that KiCad's DRC reports as dangling (a ground
stitching via boxed in by tracks, or a pre-placed escape via the router didn't
use -- either way it connects only one layer), then refill and re-check.
Plain Python; edits the .kicad_pcb text and calls kicad-cli.
"""
import pathlib
import re
import subprocess

K = pathlib.Path(__file__).resolve().parent / "kicad"
PCB = K / "handheld.kicad_pcb"
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def drc():
    subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(K / "drc.rpt"), str(PCB)],
                   check=True, capture_output=True)
    return (K / "drc.rpt").read_text()


for _ in range(3):
    rpt = drc()
    spots = set()
    for blk in re.split(r"\n(?=\[)", rpt):
        if blk.startswith("[via_dangling]"):
            for x, y in re.findall(r"@\(([\d.]+) mm, ([\d.]+) mm\): Via \[[^\]]+\]", blk):
                spots.add((float(x), float(y)))
    if not spots:
        break
    src = PCB.read_text()
    n = 0
    for x, y in spots:
        pat = re.compile(r'\n\t\(via\n(?:\t\t[^\n]*\n)*?\t\t\(at %s %s\)\n(?:\t\t[^\n]*\n)*?\t\)' % (
            re.escape(f"{x:g}"), re.escape(f"{y:g}")))
        src, k = pat.subn("", src, count=1)
        n += k
    PCB.write_text(src)
    print(f"removed {n} dangling via(s) at {sorted(spots)}")
print(re.search(r"Found \d+ violations|\*\* Found.*", rpt) and "", end="")
