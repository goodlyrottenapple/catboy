"""
Fit check: the real KiCad board (every component's 3D model) against the
OpenSCAD case.  Exports each component and the bare board from KiCad as STL,
each printed part (plus battery and display glass) from OpenSCAD in its
assembled position, then reports for every component / case-part pair whether
they collide or how close they come.

  uvx --with manifold3d --with trimesh --with numpy python check_fit.py [--gap 0.3]

Writes case/board/board_full.stl too (used by enclosure.scad's
part="kicad_closed" / "kicad_exploded").
"""
import argparse
import pathlib
import subprocess
import sys

import manifold3d as mf
import numpy as np
import trimesh

HERE = pathlib.Path(__file__).resolve().parent
CASE = HERE.parent / "case"
OUT = CASE / "board"
PCB = HERE / "kicad" / "handheld.kicad_pcb"
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
SCAD = "openscad"
PCB_T = 1.6
sys.path.insert(0, str(HERE))
import circuit  # noqa: E402

FRONT_SWITCHES = {p["ref"] for p in circuit.PARTS if p["side"] == "F"}
CASE_PARTS = ["front_asm", "cover_asm", "caps_asm", "bed_asm", "glass_asm", "battery_asm", "speaker_asm", "slider_asm"]


def kicad_stl(out, *args):
    """export; False when there was nothing to export (a part with no 3D model)"""
    pathlib.Path(out).unlink(missing_ok=True)
    r = subprocess.run([CLI, "pcb", "export", "stl", "--subst-models", "--user-origin", "100x100mm", "-f",
                        "-o", str(out), *args, str(PCB)], capture_output=True)
    return r.returncode == 0 and pathlib.Path(out).exists()


def load(path, dz=0.0):
    m = trimesh.load(str(path), force="mesh")
    if m.is_empty:
        return None
    m.apply_translation([0, 0, dz])
    mesh = mf.Mesh(vert_properties=np.asarray(m.vertices, dtype=np.float32),
                   tri_verts=np.asarray(m.faces, dtype=np.uint32))
    man = mf.Manifold(mesh)
    if man.status() != mf.Error.NoError or man.is_empty():
        # not watertight (some vendor models): use its convex hull instead
        man = mf.Manifold.hull_points(np.asarray(m.vertices, dtype=np.float32))
    return man


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gap", type=float, default=0.3, help="report pairs closer than this (mm)")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    print("exporting board ...")
    kicad_stl(OUT / "board_full.stl")
    kicad_stl(OUT / "pcb.stl", "--board-only")
    refs = [p["ref"] for p in circuit.PARTS]
    comps = {}
    for r in refs:
        f = OUT / f"c_{r}.stl"
        if not kicad_stl(f, "--no-board-body", "--component-filter", r):
            continue
        m = load(f, -PCB_T)
        f.unlink()
        if m is not None:
            comps[r] = m
    comps["PCB"] = load(OUT / "pcb.stl", -PCB_T)
    print(f"  {len(comps) - 1} components with 3D models")

    print("exporting case ...")
    case = {}
    for c in CASE_PARTS:
        f = OUT / f"{c}.stl"
        subprocess.run([SCAD, "-o", str(f), "-D", f'part="{c}"', str(CASE / "enclosure.scad")],
                       check=True, capture_output=True)
        case[c] = load(f)
        f.unlink()

    print(f"\ncollisions and gaps under {a.gap} mm:")
    bad = 0
    rows = []
    for c, cm in case.items():
        for r, m in comps.items():
            if r == "PCB" and c in ("bed_asm", "front_asm", "cover_asm"):
                continue                       # these sit on the PCB by design
            if r == "J2" and c == "glass_asm":
                continue
            inter = (cm ^ m).volume()
            if c == "caps_asm" and r in FRONT_SWITCHES and inter < 0.1:
                rows.append((2, f"  rests on {r:6} x {c:12} (cap on the plunger, by design)"))
                continue
            if inter > 1e-3:
                rows.append((0, f"  COLLIDE  {r:6} x {c:12} {inter:8.3f} mm^3"))
                bad += 1
                continue
            g = cm.min_gap(m, a.gap)
            if c == "caps_asm" and r in FRONT_SWITCHES and g < a.gap:
                rows.append((2, f"  rests on {r:6} x {c:12} (cap on the plunger, by design)"))
            elif g < a.gap:
                rows.append((1, f"  close    {r:6} x {c:12} {g:6.2f} mm"))
    for _, line in sorted(rows):
        print(line)
    if not rows:
        print("  none")
    # headroom summary: lowest back-side part vs the cover ceiling, tallest front part vs the face
    print("\nheadroom:")
    for c in ("cover_asm", "front_asm"):
        near = sorted(((case[c].min_gap(m, 3.0), r) for r, m in comps.items() if r != "PCB"))[:5]
        print(f"  {c:10} " + ", ".join(f"{r} {g:.2f}" for g, r in near))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
