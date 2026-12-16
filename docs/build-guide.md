# 🧩 Printing and assembly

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
