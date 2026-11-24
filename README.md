# memlcd handheld

A small Playdate-inspired handheld around the **Sharp LS032B7DD02** 3.16" memory
LCD (336 × 536, used landscape) and an **ESP32-S3-WROOM-1-N16R8**.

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
  make_fab.py      <- JLCPCB gerbers + BOM + CPL into fab/   (plain Python)
  lib/             <- JLC footprints/symbols/3D (via easyeda2kicad)
  kicad/           <- the KiCad project (open handheld.kicad_pro)
  fab/             <- upload these to JLCPCB
case/
  enclosure.scad   <- parametric enclosure (reads case/layout.scad)
  stl/             <- printable parts
docs/img/          <- renders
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
python3 cleanup.py                # drop dangling vias, refill, DRC
$KPY fix_islands.py               # stitch any stranded ground-pour island
python3 make_fab.py               # -> fab/
```
Then export the STLs from `case/enclosure.scad` (`-D 'part="front"'` etc.).

## Electronics

| Block | Part | JLC |
|---|---|---|
| MCU | **ESP32-S3FH4R2** bare chip: 2 × 240 MHz, 512 KB SRAM, 4 MB flash + 2 MB PSRAM in package | C3013940 |
| Clock | 40 MHz ±10 ppm crystal (CL 15 pF, 2 × 22 pF) + 24 nH series on XTAL_P | C9010, C1555, C74301 |
| Radio | LNA_IN → 1.5 pF / 2.4 nH / 1.5 pF CLC match → **U.FL** (stick-on 2.4 GHz flex antenna, see below) | C1552, C97997, C496552 |
| RF supply | VDD3P3 through an 800 mA ferrite with 10 µF / 1 µF / 100 nF | C1015 |
| USB-C (top edge) + ESD | TYPE-C-31-M-12, SRV05-4 (preferred), 2 × 5.1k CC, 2 × 22 Ω series | C165948, C85364 |
| Charger | TP4054, ~420 mA (R3 = 2.4k), JLC preferred | C32574 |
| Power path | B5819W (USB → system), AO3401A (battery → system) | C8598, C15127 |
| 3.3 V | AP2112K-3.3, 600 mA | C51118 |
| LCD 5 V | ME2108A50 boost + 22 µH FNR3015S220MT + SS14 | C14839, C167761, C2480 |
| LCD connector | Hirose FH34SRJ-10S-0.5SH (on the back, by the FPC slot) | C324723 |
| Battery voltage | 100k/100k divider → GPIO1 (ADC), ~21 µA drain | basic |
| Battery | JST-PH 2-pin, 503450 LiPo (~1000 mAh) | C295747 |
| BOOT / RESET | Alps SKRTLAE010 side-push, right edge of the cover | C110293 |
| Buttons (hand-solder) | 7× Omron B3FS-1000P (B3FS-1002P = stiffer) | C271750 |

GPIO (chosen to suit the layout around the chip):

| Function | GPIO |
|---|---|
| LCD SCS / SI / SCLK | 38 / 39 / 40 |
| LCD DISP / EXTCOMIN | 43 / 44 |
| D-pad UP / DOWN / LEFT / RIGHT | 8 / 17 / 9 / 6 |
| A / B / HOME | 2 / 4 / 5 |
| Battery voltage (ADC, ½ divider) | 1 |
| VBUS present (½ divider) | 14 |
| USB D− / D+ | 19 / 20 (native USB: flashing, serial and JTAG) |
| BOOT / RESET | GPIO0 / CHIP_PU |

Buttons are active low; enable the internal pull-ups.  Debugging is over the
S3's built-in USB serial/JTAG (no UART pads).

There is no power switch: the firmware should deep-sleep and wake on HOME
(the display keeps its image).  Unplug the battery for storage.

Display notes: 5 V for VDD/VDDA/EXTMODE from the boost, 3.3 V logic straight
from the ESP32.  EXTCOMIN needs a 1–10 Hz square wave while the panel is on.
The rated SCLK is 1 MHz typical / 2 MHz max, so a full frame takes ~95 ms:
update only changed lines.

**Antenna:** any 2.4 GHz adhesive flex antenna with a U.FL / IPEX MHF1 pigtail
(≈ 35–40 × 8–10 mm).  Stick it in the recess on the inside of the back cover
(right-hand strip) and plug it into J4.  The matching values are Espressif's
recommended starting points, untuned; range should be fine for a handheld but
isn't guaranteed without a VNA.  Don't transmit without the antenna connected.

## Ordering (JLCPCB)

* PCB: `fab/handheld_gerbers.zip`, 2 layers, 1.6 mm.
* Assembly: **Economic, bottom side only** (12 extended parts; the rest basic/preferred), `fab/handheld_bom.csv` +
  `fab/handheld_cpl.csv`.  Check every part's rotation in JLC's preview
  (EasyEDA-derived footprints occasionally need a 90°/180° tweak there).
* Not assembled: the 7 front buttons (solder them yourself), the display, the
  battery.

## Printing

* `front.stl` — face down.  **Pause at Z = 4.4 mm** and drop 6× M2 hex nuts
  into the pockets, then resume.
* `cover.stl` — back face down, no pause.
* `dpad.stl`, `btn_ab.stl`, `btn_menu.stl`, `display_bed.stl`.
* `fpc_jig.stl` — print this first (see below).

Screws (ISO 7380 button head, hex socket): 4× M2×12 through the cover, 2× M2×6
at the bottom corners.

## Assembly

1. Solder the 7 B3FS buttons on the front.
2. Stick the display bed onto the PCB front, then the display onto the bed
   (0.5 mm foam tape), threading the FPC down through the slot.
3. On the back, fold the FPC once and lock it into the FH34SRJ (fold it once
   only, Sharp allows ≤3 bends).
4. Caps into the front shell (face down), lower the PCB onto it, add the M2×6
   bottom screws.
5. Plug in the battery, stick it down (kapton under it), fit the cover, M2×12 ×4.

## Check before ordering boards

1. **FPC reach** — print `fpc_jig.stl`, tape the display on, run the ribbon
   through the slot and check the tip reaches ~3 mm into the dummy connector.
   The 13.63 mm length was read off Sharp's drawing.
2. **FPC pin 1** — the board assumes the ribbon's pin 1 is on the *top* side
   when the display is landscape with the ribbon exiting right (read from
   Sharp's fig. 14-1).  Check against the marking on your panel; if it's the
   other way, flip `LCD_PINS` order in `circuit.py` and regenerate.
3. **Battery polarity** — J3 pin 1 is `+` (silkscreen).  JST-PH LiPo packs are
   wired both ways; check before plugging in.
4. **SKRTLAE010 footprint** — JLC's land pattern puts the peg holes 0.075 mm
   from the pads (DRC exception in `handheld.kicad_dru`).
