# 🛠️ Regenerating the board and case

Everything in `hardware/` and `case/` is generated from code. This is how to rebuild it.

The PCB is the middle layer of a "sandwich": a printed front shell sits on its
front, a printed back cover ("hump") covers the top part of its back where all
the electronics are, and the rest of the back is bare PCB.

```
hardware/
  layout.py        <- single source of truth for every dimension (run it after editing)
  circuit.py       <- every part: footprint, JLC number, side, position, pad -> net
  gen_pcb.py       <- builds kicad/handheld.kicad_pcb        (KiCad's Python)
  gen_sch.py       <- builds kicad/handheld.kicad_sch        (plain Python)
  route.py         <- DSN export / SES import for Freerouting (KiCad's Python)
  cleanup.py       <- drops dangling vias/stubs after routing (KiCad's Python)
  fix_islands.py   <- stitches stranded ground-pour islands   (KiCad's Python)
  make_fab.py      <- JLCPCB gerbers + BOM + CPL into fab/   (plain Python)
  extract_rp2350_ref.py <- one-off: lifts the RP2350 regulator block out of
                      Raspberry Pi's "Minimal" KiCad board into lib/
  lib/             <- JLC footprints/symbols/3D (via easyeda2kicad), rpi.pretty +
                      rp2350_ref.json (Raspberry Pi's reference block)
  kicad/           <- the KiCad project (open handheld.kicad_pro)
  fab/             <- upload these to JLCPCB
case/
  enclosure.scad   <- parametric enclosure (reads case/layout.scad); part="..." picks a part
  jigs.scad        <- switch soldering jigs
  stl/             <- printable parts (+ jigs; dpad_variants/ = D-pad feel experiments)
firmware/          <- C firmware (Pico SDK 2.3.1, Nix flake): see firmware/README.md
  src/main.c       <- the Game Boy emulator (Peanut-GB core)
  src/boardtest.c  <- board test for new units
  src/lcdspeed.c   <- display clock sweep
  micropython/     <- the original MicroPython bring-up scripts and demo
docs/img/          <- renders
AGENTS.md          <- developer guide (people and coding agents)
```

## Regenerating

Everything for the board, in one go (≈2 min; auto-routes with Freerouting):
```sh
FREEROUTING=/path/to/freerouting-2.5.0.jar hardware/build.sh
```
Step by step:
```sh
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
cd hardware
python3 layout.py                 # dimensions -> case/layout.scad, layout.json (runs collision checks)
$KPY gen_pcb.py                   # placed board, pours, stitching vias, keep-outs
python3 gen_sch.py                # schematic (+ ERC-clean symbol library)
$KPY route.py export              # -> kicad/handheld.dsn
java -jar freerouting-2.5.0.jar -de kicad/handheld.dsn -do kicad/handheld.ses -inc GND \
     --router.max_passes=150 --router.automatic_neckdown=false --gui.enabled=false
$KPY route.py import              # tracks in, zones filled
$KPY cleanup.py                   # drop dangling vias / stubs, refill
$KPY fix_islands.py               # stitch any stranded ground-pour island
python3 make_fab.py               # -> fab/
```
Then export the STLs from `case/enclosure.scad` (`-D 'part="front"'` etc.).

**Renders** for the docs (`docs/img/front.png`, `exploded.png`,
`kicad_exploded.png`) come from `case/render.sh`, in the printed unit's
colours (`C_FRONT`, `C_COVER`, `C_CAPS`, `C_PCB`, `C_GLASS` in
`enclosure.scad`); the back view needs `case/board/board_full.stl` from the
fit check below.

**Fit check** (real board vs. case): exports every component's 3D model from
KiCad and every printed part from OpenSCAD in its assembled position, then
reports collisions and anything closer than 0.3 mm:
```sh
uvx --with manifold3d --with trimesh --with numpy python hardware/check_fit.py
```
It also writes `case/board/board_full.stl`, which `enclosure.scad` shows inside
the case with `part="kicad_closed"`, `"kicad_exploded"` or `"kicad_section"`
(cut at `SECTION_X`).
