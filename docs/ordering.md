# 🛒 Ordering

Where the parts come from, and what to check before ordering boards.

## Ordering (Digi-Key: the parts JLC doesn't fit)

`hardware/digikey/handsolder.csv`, per handheld (upload it in Digi-Key's
cart / BOM manager and multiply the quantities by the number of units):

| Digi-Key | Part | Qty | For |
|---|---|---|---|
| SW423CT-ND | Omron B3FS-1000P | 8 | SW1–SW7, SW9 front buttons |
| CKN9559-ND | C&K OS102011MA1QN1 | 1 | SW10 power switch |
| 668-1436-ND | PUI AS02008MR-LW152-R | 1 | speaker (wires to J4) |
| 1908-1366-ND | Jauch LP523450JU+PCM+2 WIRES 70MM | 1 | battery (wires to J3) |
| 425-LS032B7DD02-ND | Sharp LS032B7DD02 | 1 | display (FPC into J2) |

The Jauch battery is being discontinued (and Digi-Key ships lithium cells by
ground only).  A drop-in alternative is a generic 523450 LiPo with a
protection board and 3 wires (red +, black −, yellow/white 10 kΩ NTC), e.g.
[eBay 358179755340](https://www.ebay.co.uk/itm/358179755340): 1000 mAh,
~50 × 34 × 5.2 mm, so it fits the same fence and cover with no changes.  Buy
one that says it has a protection board (PCM): the board has no
over-discharge cut-off of its own.

`hardware/digikey/wifi_addon.csv` adds one ESP-12F (Adafruit 2491,
1528-1438-ND) per board ordered with the `_nowifi` BOM.  Not in either list:
the M2 screws and nuts, foam and kapton tape.

## Ordering (JLCPCB)

* PCB: `fab/handheld_gerbers.zip`, 2 layers, 1.6 mm.  The 2 mm
  NPTH hole and 1.6 × 4 mm oblong slot under the display (REG1, REG2) register the
  display bed; they're in the drill file, so no special option is needed.
* Case registration: the board has holes for small pegs on the shells (the
  two hidden tooling holes TH1/TH2 and two 1.34 mm NPTH holes CP1/CP2 below
  them; `add_slots.py` places them after routing and writes
  `case/reg_slots.scad`).  The pegs themselves are switched off in
  `enclosure.scad` (`CASE_PEGS_ON`, `CASE_POSTS_*_ON`): at that size they
  snapped off the prints.  The screws locate the shells.
* Tooling holes: the board has JLC's three 1.152 mm NPTH assembly tooling
  holes (TH1-TH3), so JLC shouldn't drill its own.  Two sit near the top
  corners, inside the back cover's footprint (hidden front and back); the
  third is bottom centre.  If the order review says
  they'll add tooling holes anyway, ask them to use these.
* Assembly: **Economic, bottom side only**, `fab/handheld_bom.csv` +
  `fab/handheld_cpl.csv` — or `handheld_bom_nowifi.csv` +
  `handheld_cpl_nowifi.csv` for boards without the Wi-Fi module.
  Extended-part fees: RP2354A, its 3.3 µH inductor, USB-C, the FPC connector,
  and the ESP-12F (that one only on the with-Wi-Fi order).  Everything else is
  basic or preferred.
* In JLC's placement preview check every rotation, especially **L1** (the
  AOTA inductor's polarity dot must match the silkscreen dot: Raspberry Pi
  found the regulator misbehaves with the inductor the wrong way round), U6
  (pin 1) and Y1.
* Not assembled: the 8 front buttons (hand-soldered), the display, the
  battery and the speaker (their wires go through the J3 / J4 holes).
* The CPL already converts bottom-side rotations to JLC's convention (KiCad's
  0/180 swap for bottom parts) -- still check every part in JLC's preview:
  pin 1 / polarity marks on U6, U3, U5, U7, U8, Y1, Q1, Q2, Q3, L1, D2-D6, and that
  J1's mouth is at the board edge, and J2 (back-flip) has its solder tails
  away from the FPC slot and its FPC opening (mounting-tab side) towards it.

## Check before ordering boards

1. **FPC reach** — print `fpc_jig.stl`, tape the display on, run the ribbon
   through the slot and check the tip reaches ~3 mm into the dummy connector.
   The 13.63 mm length was read off Sharp's drawing.
2. **FPC pin 1** — the board assumes the ribbon's pin 1 is on the *top* side
   when the display is landscape with the ribbon exiting right (read from
   Sharp's fig. 14-1).  Check against the marking on your panel; if it's the
   other way, flip `LCD_PINS` order in `circuit.py` and regenerate.
3. **Battery polarity** — J3 pad 1 is `+` (silkscreen).  The Jauch pack's
   leads (and the generic 523450's) are red = +, black = −; check with a meter before soldering, the
   charger has no reverse-polarity protection.
4. **L1 orientation** — see [Ordering (JLCPCB)](#ordering-jlcpcb) above.
