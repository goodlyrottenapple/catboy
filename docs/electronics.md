# 🔌 Electronics

Parts, pin map and design notes for the CatBoy board.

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
| Battery | Jauch LP523450JU+PCM+2 WIRES 70MM (Digi-Key 1908-1366-ND): 950 mAh, 52.5 × 34.8 × 5.8 mm, built-in protection board, bare wire leads through two plated holes (J3, 1.0 mm) in the empty strip left of the pack; 0.6 mm battery tracks.  The Jauch is being discontinued; alternative: a generic 523450 3-wire pack ([eBay 358179755340](https://www.ebay.co.uk/itm/358179755340): 1000 mAh, ~50 × 34 × 5.2 mm, 10k NTC) — see [Assembly step 6](build-guide.md#assembly) | **hand-solder** |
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
