# CatBoy

A small Playdate-inspired handheld around the **Sharp LS032B7DD02** 3.16" memory
LCD (336 × 536, used landscape), a **Raspberry Pi RP2354A** and an optional
**ESP-12F** (ESP8266) Wi-Fi coprocessor.  Its firmware is a Game Boy (DMG)
emulator with a widescreen mode for Pokémon Red/Blue, sound, saves and a
settings menu; there's also a board test for freshly assembled units.

![CatBoy, assembled (render)](docs/img/kicad_closed.png)

* Everything here is generated from code: the PCB from `hardware/*.py`, the
  case from `case/enclosure.scad`, the firmware from `firmware/`.
* **Writing software for it?** Start with [`AGENTS.md`](AGENTS.md) (for people
  and coding agents alike) and [`firmware/README.md`](firmware/README.md).
* **The display is overclocked** well past Sharp's rating, and every panel
  tolerates a different clock: see [Display clock](#display-clock-overclocked).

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

**Fit check** (real board vs. case): exports every component's 3D model from
KiCad and every printed part from OpenSCAD in its assembled position, then
reports collisions and anything closer than 0.3 mm:
```sh
uvx --with manifold3d --with trimesh --with numpy python hardware/check_fit.py
```
It also writes `case/board/board_full.stl`, which `enclosure.scad` shows inside
the case with `part="kicad_closed"`, `"kicad_exploded"` or `"kicad_section"`
(cut at `SECTION_X`).

## Electronics

Chosen to keep JLCPCB's per-part "extended" fees to a minimum: everything is a
basic or preferred part except the five marked **fee** below.

| Block | Part | JLC |
|---|---|---|
| MCU | **RP2354A**: 2 × Cortex-M33 150 MHz, 520 KB RAM, 2 MB flash in package | C41378174 **fee** |
| Core regulator | Abracon AOTA-B201610S3R3 3.3 µH (Raspberry Pi's required part) + the reference board's caps, zones and layout, copied exactly | C42411119 **fee** |
| Clock | 12 MHz X322512MSB4SI, 2 × 22 pF, 1k drive resistor | basic |
| Wi-Fi (optional) | **ESP-12F** (ESP8266, PCB antenna, castellated, ships with AT firmware) | C19949064 **fee** |
| USB-C (top edge) + ESD | TYPE-C-31-M-12, SRV05-4, 2 × 5.1k CC, 2 × 22 Ω | C165948 **fee**, rest preferred/basic |
| Charger | TP4054, ~420 mA (R3 = 2.4k), CHRG → GPIO27 | preferred |
| Power path | B5819W (USB → system), 2 × AO3401A back-to-back (battery → system; Q1 + Q3, drains joined, so the switch really cuts the battery) | basic |
| Power switch | C&K OS102011MA1QN1 right-angle slide (Digi-Key CKN9559-ND) on the left edge, worked by a printed Game Boy-style slider in the cover's side wall; it switches only the AO3401As' shared gate (1M pull-up, 100k via the switch, 1N4148W from VBUS), so it carries µA | **hand-solder** (+ basic parts) |
| 3.3 V | 2 × XC6206 (200 mA): one for the MCU + display logic, one for the Wi-Fi module alone (+ 22 µF + 100 µF) | basic |
| LCD 5 V | ICL7660 charge-pump doubler (3.3 → ~6 V) + HT7550 LDO, no inductor | preferred |
| RESET | TS-1187A top-push tact under a flexing tab cut into the back cover (a stiff, deliberate press) | basic |
| BOOTSEL | the front **B** button (1k + Schottky to QSPI_SS) | basic |
| Battery voltage | 100k/100k divider → GPIO29 (ADC3), ~21 µA drain | basic |
| LCD connector | Hirose FH34SRJ-10S-0.5SH (on the back, by the FPC slot) | C324723 **fee** |
| Battery | Jauch LP523450JU+PCM+2 WIRES 70MM (Digi-Key 1908-1366-ND): 950 mAh, 52.5 × 34.8 × 5.8 mm, built-in protection board, bare wire leads through two plated holes (J3, 1.0 mm) in the empty strip left of the pack; 0.6 mm battery tracks.  The Jauch is being discontinued; alternative: a generic 523450 3-wire pack ([eBay 358179755340](https://www.ebay.co.uk/itm/358179755340): 1000 mAh, ~50 × 34 × 5.2 mm, 10k NTC) — see Assembly step 6 | **hand-solder** |
| Buttons | 8× Omron B3FS-1000P (B3FS-1002P = stiffer): D-pad, A, B, HOME (Start), SELECT | **hand-solder** |
| Speaker | PUI AS02008MR-LW152-R (Digi-Key 668-1436-ND): 20 mm, 8 Ω, 3.2 mm, wire leads, in a pocket in the back cover firing through a grille; leads through two plated holes (J4, 1.0 mm) by the battery's bottom-left corner, next to J3 and clear of the SMD parts (driver in the strip left of the battery) | **hand-solder** |
| Speaker driver | AO3400A low-side on GPIO20 PWM (100k gate pull-down), 2 × 10 Ω 1206 from VSYS (≤ ~150 mA), B5819W flyback | basic |

GPIO (chosen to suit the layout around the chip):

| Function | GPIO |
|---|---|
| LCD SCLK / SI | 2 (SPI0 SCK) / 3 (SPI0 TX) |
| LCD SCS / DISP | 4 / 7 |
| LCD EXTCOMIN | 6 (PWM3 A) |
| D-pad UP / DOWN / LEFT / RIGHT | 16 / 17 / 18 / 19 |
| A / B / HOME (Start) / SELECT | 12 / 13 / 14 / 11 |
| Speaker (PWM2 A) | 20 |
| Wi-Fi UART TX / RX | 24 / 25 (UART1) |
| Wi-Fi EN / IO0 | 8 / 22 |
| Battery voltage (ADC3, ½ divider) | 29 |
| Charging (TP4054 CHRG, open drain) | 27 |
| USB | native (drag-and-drop UF2 boot, CDC serial) |
| SWD | pads on the back: SWCLK, SWDIO, GND |

USB presence has no divider of its own: firmware sees it from the USB stack
(and CHRG while charging).

Buttons are active low; enable the internal pull-ups (B has an external 10k
pull-up as well; GPIO27 needs the internal pull-up).

Speaker: drive GPIO20 as PWM (e.g. a ~60–100 kHz carrier with the sample as
the duty, or plain square waves for chiptune channels).  It idles low (a 100k
pull-down on the FET's gate keeps it off until the pin is driven), so leave it at 0 % duty when silent:
the series resistors keep a stuck-on output safe (~150 mA), but it wastes
battery.

**Boot / reset.** Firmware updates normally need no buttons (`picotool reboot
-u`, or a 1200-baud touch).  To force USB boot: hold **B** and press the
RESET tab on the back (or hold B while switching on).  B works as a normal button while
running, and waking from sleep should be done with HOME (or anything but B) if
you use POWMAN power-down (it restarts the chip; a held B would start the
bootloader instead of your game).  DORMANT sleep doesn't have that caveat.

**Wi-Fi.** The ESP-12F runs Espressif's AT firmware (Ai-Thinker ship it
installed) over UART1.  It sits on its own 3.3 V regulator, held off (EN low)
until firmware enables it; IO0 is wired to the RP2354 too, so the RP2354 can
reflash the module (e.g. esp-serial-flasher).  The XC6206 is good for the
ESP8266's ~170 mA TX bursts with the 100 µF bulk cap; if you see brown-outs,
lower the TX power (`AT+RFPOWER`).  Nothing else is placed within 3 mm of the
module, so it can be left off the JLC order and hand-soldered later (use the
`_nowifi` BOM/CPL), and there is no copper under its antenna.

Power switch: OFF disconnects the battery from everything except the charger
(and the ~21 µA battery-voltage divider), so charging still works with it
off; with USB plugged in the device runs from USB whatever the switch says.
While on, the firmware can still sleep and wake on HOME (the display keeps its
image).

Display notes: 5 V for VDD/VDDA/EXTMODE from the charge pump + LDO (the panel
draws µA), 3.3 V logic straight from the RP2354.  EXTCOMIN needs a 1–10 Hz
square wave while the panel is on.  The rated SCLK is 1 MHz typical / 2 MHz
max (a full frame then takes ~95 ms); the firmware runs it far faster, see
below.  Sharp's
recommended parts sit by the connector (1 µF on 5 V, 1 nF on DISP): set the
DISP pin to 12 mA drive so its edge stays inside the 50 ns rise-time limit.
Power-up per Sharp: keep SCLK/SI/SCS/DISP/EXTCOMIN low until the 5 V rail is
up, initialise (clear), then raise DISP.  For EXTCOMIN, the PWM bottoms out at
~4.5 Hz (phase-correct, divider 255) at 150 MHz, inside the 1–10 Hz window, or
toggle the pin from a timer.  On the battery-sense ADC pin, disable the digital
input (`adc_gpio_init` does) to avoid RP2350 erratum E9's leakage.

## Display clock (overclocked)

Sharp rates the LS032B7DD02's serial clock (SCLK) at **1 MHz typical, 2 MHz
maximum**.  At 2 MHz a full frame (536 lines × 44 bytes) takes ~95 ms, about
10 fps, too slow for a game.  **CatBoy drives it well past that rating**, by
default at **8.33 MHz** (`LCD_BAUD_SAFE` in `firmware/src/lcd.h`): ~23 ms per
frame, ~40 frames shown per second, while the emulator keeps the game at
full speed by skipping frames the panel can't take.

**Every panel has its own limit.**  Above it the picture breaks up: speckles,
streaks, shifted or garbled lines, and at worst a mostly-garbled screen that
looks like a bad FPC connection.  Measured so far:

| Panel | Clean up to |
|---|---|
| the first unit | 12.5 MHz |
| two later batches | 9.38 MHz (garbled at 12.5) |

So the default sits a step below the slowest panel seen.  To check a panel
(or after a display swap):

* `cd firmware && nix run "path:$PWD#lcdspeed"`: cycles the clock from
  ~2 MHz up to 12.5 MHz, ~4 s per step, the current speed in big digits over
  a flickering checkerboard and a grey ramp.  Note the fastest step that
  stays perfectly clean.
* `nix run "path:$PWD#boardtest"`: hold HOME and press Up / Down to step
  the clock (shown with the measured frame rate).  The choice is **saved**
  in the settings sector two seconds later, and the emulator then uses it
  instead of the default.

The clock is a whole divider of the peripheral clock (= the CPU clock), so
the same request can land a little differently in the board test (150 MHz)
and the emulator (266 MHz); the driver always picks the fastest rate at or
below the one asked for.  Running out of spec has caused no damage so far
(the panel is only ever written to), but it is out of spec: margins may
shrink with temperature or between batches, so leave a step of headroom.
If a screen looks garbled, try a slower clock *before* reseating the FPC.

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

## Printing

* `front.stl` — face down.  **Pause at Z = 4.4 mm** and drop 6× M2 hex nuts
  into the pockets, then resume.  (Two ribs under the face, a cross between
  the D-pad and A/B, stiffen it over the controls.)
* `cover.stl` — back face down, no pause.  It has the RESET tab (a U-slot
  through the back leaves a 4 mm tongue with a post onto the switch; it
  strains ~4 % at full travel, fine in PETG, near the limit in PLA), the
  speaker pocket, grille and snap-in ring, and small U clips along the
  USB-C edge for the speaker leads.
* `dpad.stl`, `btn_ab.stl`, `btn_menu.stl` (HOME + SELECT caps).
  `dpad_variants/` holds numbered D-pad experiments (nub height, lip).
* Jigs (optional): `switch_jig_1.stl` / `switch_jig_2.stl` hold the B3FS
  switches square while soldering (pegs into the board's holes, clamp
  them); `battery_jig.stl` sits on the board's back like the cover and
  guides the taped battery into place.
* `display_bed.stl` — a solid plate under the whole display, printed display
  face down with its two registration pegs (round + oblong) pointing up.  The
  pegs follow the PCB's hole and slot, which `add_slots.py` places after
  routing (`case/reg_slots.scad`): re-export the bed after every board build.
* `pwr_slider.stl` — the power-switch slider (block down, ridged knob up).
* `board_back_fit.stl` (optional) — the PCB with its back-side parts, front
  face down, for a fit test in the printed case before ordering.
* `fpc_jig.stl` — print this first (see below).

Screws (ISO 7380 button head, hex socket): 4× M2×12 through the cover, 2× M2×6
at the bottom corners.

## Assembly

1. If the Wi-Fi module wasn't
   assembled, solder the ESP-12F now (castellated pads, easy with an iron).
   Fit the power switch SW10 on the back (lever towards the left edge) and
   solder it from the front; trim its pins to ≤ 1 mm (the display bed has
   pockets over them).  ON is the lever position that connects pins 1 and 2
   (pin 1 = square pad): check with a meter.
2. Solder the 8 B3FS buttons on the front.
3. Push the display bed's pegs into the hole and slot in the PCB front (they
   only fit one way round), tape it down, then stick the display onto the bed
   (0.5 mm foam tape), threading the FPC down through the slot.
4. On the back, fold the FPC once and lock it into J2 (fold it once only,
   Sharp allows ≤3 bends).
5. Caps into the front shell (face down), lower the PCB onto it, add the M2×6
   bottom screws.
6. Battery: tape the pack to the board's back through `battery_jig.stl`
   (pegs in the screw holes, battery in through the window, jig lifted off),
   or stick it inside the cover's fence (kapton under it); leads out of the
   bottom-left gap.  Trim the wires to length, strip
   and tin ~3 mm, push them through J3 from the back — **red into `+` (square
   pad), black into `-`** (silkscreened) — and solder.  On the front, trim the
   leads to ≤ 1 mm: the display bed has a 1.8 mm pocket over J3's `-` hole,
   nothing more.
   With the generic 3-wire 523450 pack: it's ~2.5 mm shorter than the fence,
   so tape it down firmly (it mustn't slide) and run its leads along the
   spare gap at its end to the bottom-left lead gap.  The third wire
   (yellow/white) is a 10 kΩ thermistor; the TP4054 has no temperature
   input, so cut it short and insulate the end with heat-shrink.  Check the
   colours with a meter first: red–black ≈ 3.7–4.2 V, NTC–black ≈ 10 kΩ.
7. Speaker: press it into the ring on the inside of the cover, diaphragm
   towards the grille, until the two spring hooks click over its rim; leads
   out of the ring's notch.  The leads can't cross the battery (it fills
   the cover to within 0.4 mm); tuck them into the U clips along the
   cover's USB-C edge and route them round to J4.
   Strip, push them through J4 from the back (`+` = square pad; polarity only
   sets the phase), solder, and trim the front to ≤ 1 mm.
8. Push the slider's pocket onto the power switch's lever (ridged knob
   outwards), then lower the cover: the notch in its left wall drops over
   the knob, and the slider is captive from then on.  M2×12 ×4.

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
4. **L1 orientation** — see Ordering.

## Bring-up (MicroPython)

A blank board boots into the USB bootloader (an `RP2350` drive appears).  Copy
MicroPython's **SEEED_XIAO_RP2350** UF2 onto it (micropython.org/download):
same RP2350A, 12 MHz crystal and **2 MB** flash as the RP2354A.  Don't use the
Pico 2 build: it assumes 4 MB, and its filesystem would wrap round onto the
firmware.  On a Mac laptop, approve the "allow accessory" prompt when it
reboots as MicroPython.  Then:

The C firmware (`firmware/`) has its own board test (`nix run .#boardtest`,
see [firmware/README.md](firmware/README.md)); the MicroPython scripts below
are the original bring-up tools, kept in `firmware/micropython/`.

    uvx mpremote cp firmware/micropython/boardtest.py :
    uvx mpremote exec "import boardtest as t; t.power()"      # clocks, VBAT, CHRG, die temp
    uvx mpremote exec "import boardtest as t; t.lcd_test()"   # test pattern
    uvx mpremote exec "import boardtest as t; t.demo(30)"     # buttons, drawn on the LCD
    uvx mpremote exec "import boardtest as t; t.buttons(20)"  # buttons, printed
    uvx mpremote exec "import boardtest as t; t.beep()"       # speaker
    uvx mpremote exec "import boardtest as t; t.wifi()"       # ESP-12F: AT, version, scan

`boardtest.py` has a minimal LS032 driver: a whole frame is one 23.6 kB SPI
write (225 ms at 1 MHz), and `show(first, last)` sends only some lines.

Boot: `firmware/micropython/main.py` shows the silkscreen cat for 3 s, then loops the RPG
mockup below (if `demo.py` and `assets/` are on the board; otherwise the cat
stays up).  `cat.bin` is made by `uvx --with pillow python
firmware/micropython/make_splash.py` from `hardware/lib/cat.json`; upload with
`cd firmware/micropython && uvx mpremote cp boardtest.py cat.bin main.py : + reset`.
mpremote interrupts the loop (Ctrl-C) and soft-resets the board before each
command, which also stops the display's EXTCOMIN timer; `mpremote reset` (or a
replug) starts everything again.

RPG mockup (`firmware/micropython/demo/`, non-interactive, original art): a hooded cat
walks into tall grass and the silkscreen cat battles a wild MOSSLET, drawn as a
Game Boy emulator would show it here (4 shades as 2 × 2 dot patterns, a
268 × 168 GB-pixel widescreen view), ~30 fps with the panel's SPI at 12 MHz.

    uvx --with pillow --with numpy python firmware/micropython/demo/make_assets.py
    cd firmware/micropython && uvx mpremote cp demo/demo.py : + cp -r demo/assets : + exec "import demo; demo.run(3)"

## Licence

MIT (see [LICENSE](LICENSE)), hardware and case files included.  Third-party
parts keep their own terms: Peanut-GB and minigb_apu (MIT, fetched by the
Nix flake), the Spleen font (BSD-2-Clause, generated at build time), the
LCSC/EasyEDA footprints and 3D models in `hardware/lib/`, and Raspberry Pi's
RP2350 reference layout (`hardware/lib/rp2350_ref.json`, `rpi.pretty`).
No Game Boy ROMs are included.
