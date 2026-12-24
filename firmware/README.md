# CatBoy firmware: Game Boy emulator (Peanut-GB), board test, display speed sweep

C firmware for the RP2354A. It replaces MicroPython, which is restored by
re-flashing the XIAO RP2350 UF2. The core is [Peanut-GB](https://github.com/deltabeard/Peanut-GB)
(MIT, DMG only).

## Welcome screen

To choose between Jingle Cats and the emulator at boot, install the
One Cat sprites as described in `firmware/assets/README.md` and run
`nix run "path:$PWD#welcome"` from `firmware/`. This installs
`welcome.uf2` and leaves the cartridge slot and saves in place.
The standalone `gb.uf2` and `xmas.uf2` images still boot directly
into the emulator and demo respectively.

After the CAT BOY logo, use **Up**, **Down** or **SELECT** to choose
**Merry Christmas** or the installed Game Boy title. Press **A** to
start. There is no timeout. A valid game is highlighted first. An
empty or unsupported cartridge slot leaves the demo available.
To return to the welcome screen, press **RESET** without holding B.
For games with saves, save in the game and hold **HOME** to flush pending
save data before resetting.

The welcome screen runs on core 0. Only the Game Boy selection starts
core 1 and attaches the cartridge save. Merry Christmas reuses the
emulator's LCD buffers and its small-ROM cache for the background.
The sprites and recorded samples stay in flash in the combined build.

## How it works

* **Display:** the emulator draws into the middle 160 columns of a frame
  230 Game Boy pixels wide. That frame is scaled by 332/144 to 530 × 332,
  with square pixels and a 2–3 px border round the screen, its corners
  rounded to follow the case window (1.5 mm = 11.8 dots); each Game Boy
  pixel becomes 2 or 3 dots. The four shades are a 4 × 4 dither on the
  screen grid; the grey style sets how many of every 16 dots are black.
* **Widescreen (Pokémon Red/Blue):** the 35 columns on each side show more
  of the overworld, drawn from the game's own memory (`src/widescreen.c`,
  with addresses from the pret/pokered disassembly). The game keeps its
  map as 32 px blocks, with a 3-block margin from the neighbouring maps;
  the side columns are looked up block → tile (the tileset in ROM) →
  graphics (already in video memory) → palette. Each frame, every visible
  tile is checked against that prediction, using whichever of the
  background or window layer shows there. Text boxes and menus keep their
  size: beside each row a box spans edge to edge (dialog text), both
  sides are white, so the box's white runs across the whole screen while
  the map shows above and below. Boxes touching only one edge (the START
  menu, item list, save info) float over the map, which carries on beside
  them. The sides use each line's own palette (fades change it
  mid-frame), and while the game has the LCD off (loading a map) the last
  frame stays up. Walking into a connected map, the game swaps in the new
  map's data mid-frame; for the frame or two that can't be predicted, the
  previous sides are reused, moved with the scroll. The intro (Game Freak logo and the Gengar/Nidorino fight),
  drawn letterboxed in a 160 x 80 band, is zoomed to the full width instead
  (rows 22-122, about 3.3 dots per pixel, scaled straight to the panel).
  Battle transitions (the
  flashes and the black wipe) run across the whole width. Full-screen
  menus, battles
  and other non-map screens get white sides; so do other games. People
  and objects outside the original view (which the game stops drawing)
  are drawn from the game's object table, standing and facing the way
  they last faced, wherever no box covers them; sprites reaching past the
  edge of the original screen are completed in the side columns.
  The game shows sprites one frame behind the scroll, so while you walk
  NPCs would shake 2 px against the map; on the overworld the emulator
  holds the scroll back a frame to match (line 0 is redrawn at the held
  scroll).
* **Two cores:** core 0 runs the emulator (about 4–6 ms per frame for
  Pokémon Red) and fills the side columns. Core 1 converts each finished
  frame into panel lines (about 8.3 ms) and sends it by DMA while core 0
  runs the next one. The SPI uses 16-bit words (in 8-bit mode it idles
  between bytes). Sharp rates the panel's clock at 2 MHz; the first panel
  was clean at 12.5 MHz, later ones only up to ~9.4 MHz, so the firmware
  uses 8.33 MHz (`LCD_BAUD_SAFE` in `lcd.h`): ~23 ms per frame, ~40 frames
  shown per second. The game still runs at full speed: when the panel is
  busy, a frame is skipped rather than waited for. Panels differ: find a
  panel's limit with `nix run .#lcdspeed` (cycles 2 -> 12.5 MHz with the
  speed on screen) or the board test (HOME + Up / Down), which saves the
  choice in the settings sector; the emulator then asks for that clock
  (`settings_lcd_hz()`) instead of `LCD_BAUD_SAFE`.
* **Charging screen:** the power switch can't be read (with USB in, the
  power path ignores it, and nothing senses it), so the firmware infers it:
  after a real power-up (not a flash, watchdog or RESET) while the charger's
  CHRG pin says it's charging, it shows a battery filling up instead of
  starting the game. Any button carries on into the game. A board powered
  up on USB with a full battery (CHRG released) still starts the game.
* **Code:** the firmware runs from RAM (`copy_to_ram`). The CPU runs at
  266 MHz (`CPU_KHZ`, core at 1.20 V). Emulation costs ~3.5 ms per frame
  plus ~0.57 µs per Game Boy instruction, so a frame where the game never
  halts (menus, map loads: ~17,500 instructions) takes ~13 ms; at 200 MHz
  that was ~17 ms, over the 16.7 ms budget, and the game and its music
  slowed. The stats line's `prof:` breaks it down (cpu / apu / widescreen,
  flash cache hit rate).
* **ROM:** it is loaded separately, at flash offset 1 MiB (`0x10100000`),
  up to 1 MiB. ROMs up to 128 KiB (`ROM_RAM_MAX`) are copied into RAM at
  boot; larger ones are read from flash through the 16 KiB XIP cache (~99 %
  hits in Pokémon).
* **Saves:** the game's save RAM is written to flash at `0x0F0000`, one
  4 KB block at a time and only where it changed. That happens a second
  after the game stops writing to it, when the menu opens, and before a
  reset. There are no save states: as on a real Game Boy, only what the
  game itself saves (in Pokémon: START → SAVE) survives a power cycle. Autosave rewrites any one block at most every 30 s.
  Some games, Pokémon included, use part of save RAM as scratch space; the
  limit stops that wearing out one block while a real save in other
  blocks still goes straight to flash. A save only loads for the ROM it belongs to.
  Loading a different ROM and saving overwrites the old game's save.
* **Menu:** hold HOME for half a second; a tap is START. It pauses the game
  and offers Speed (1×, 2×, or Max, about 3.3× in
  Pokémon; the screen shows every 2nd or 4th frame), Widescreen on/off, Greys (Light, Classic, Dark or Contrast,
  with a swatch), Battery indicator on/off, and Reset game (press A
  twice). Use the D-pad to move, left/right to change a value, A to select,
  and B, START, a HOME tap (or Esc in the keys tool) to close. Settings are stored in flash.
* **Power-on logo:** a "CAT BOY" wordmark in the style of the Game Boy
  Color's GAME BOY logo (own letterforms, built by `tools/mklogo.py`): the
  letters pop in one after another, light grey to black, a shine sweeps
  across, then it holds (about 3 s), with a chime at the saved volume (a
  blip per letter, a run up into a ringing ding with the shine); any button
  skips it.
* **Status badge** (top-right corner, over the game; only the icon and a
  1-dot white outline cover the picture; over solid black it's drawn
  white instead, with no outline): a small battery icon, filled according to a rough estimate from the cell voltage, with
  a lightning bolt beside it while charging. "SAVE ERR" shows under it if
  writing a save to flash fails.
* **Sound:** minigb_apu (MIT, from Peanut-GB's examples) emulates the
  Game Boy's four channels, one frame of samples (548 at ~32.7 kHz) per
  emulated frame. `src/audio.c` mixes them to mono and plays them as PWM
  on the speaker pin (GPIO20 -> Q2), a ~195 kHz carrier whose 10-bit duty
  DMA steps from a ring buffer at the sample rate. Q2 can only pull the
  speaker one way, so the sound rides on a bias that follows its loudness
  and decays to zero in silence. Volume is a 0-10 slider in the menu (~3 dB a step,
  0 = off), also SELECT + Up / Down in game, which shows a bar in the
  status badge and is saved after 3 s; fast-forward is silent. `B` over USB plays a test arpeggio.
* **Input:** the buttons are A, B, SELECT and the D-pad, with HOME acting as
  START (tap) and the menu (hold). Keys sent from the Mac over USB
  (`tools/keys.py`) are added to them; Esc opens the menu.
* **Font:** the menu font is Spleen 5×8 (BSD-2-Clause). It is generated
  from nixpkgs at build time by `tools/mkfont.py`.
* **Status:** the USB serial port prints fps (game and display), game
  speed, emulation and render time, the display clock and VBAT every 2 s,
  and a `prof:` line (cpu / apu / widescreen µs per frame, flash cache
  accesses and hit rate).

## Build (Nix, pinned by `flake.lock`)

Use a `path:` flake reference (it also picks up files not yet committed):

```sh
cd firmware
nix build "path:$PWD"             # -> result/gb.uf2
nix develop "path:$PWD"           # shell: arm gcc, cmake, ninja, picotool, PICO_SDK_PATH
#   cmake -S . -B build -G Ninja && cmake --build build
```

## Load

A blank board starts in BOOTSEL. To force BOOTSEL by hand, hold **B** while
powering on (or while pressing RESET). Once this firmware runs, `picotool`
resets it into BOOTSEL over USB by itself.

```sh
nix run "path:$PWD#flash"                       # gb.uf2 (emulator)
nix run "path:$PWD#xmas"                        # xmas.uf2 (Christmas demo)
nix run "path:$PWD#welcome"                     # welcome.uf2 (choose at boot)
nix run "path:$PWD#boardtest"                   # board test (new boards)
nix run "path:$PWD#lcdspeed"                    # display clock sweep
nix build "path:$PWD#roms" -o roms              # free test ROMs: dmg-acid2.gb, libbet.gb
nix run "path:$PWD#rom" -- roms/libbet.gb       # ROM -> flash 0x10100000, then reboot
nix run "path:$PWD#keys"                        # play from the keyboard + see fps
```

ROMs are not in the repo. Use dumps of cartridges you own. The two test
ROMs come from their authors' releases: dmg-acid2 (MIT) and Libbet and the
Magic Floor (zlib).

## Board test (new boards)

`src/boardtest.c` is a separate firmware for checking a freshly assembled
board. A board with blank flash starts in BOOTSEL, so:

```sh
nix run "path:$PWD#boardtest"                   # load the test
nix run "path:$PWD#flash"                       # afterwards: the emulator again
```

At power-on it plays the emulator's CAT BOY boot animation and chime (any
button skips it), then shows full-screen patterns (white, black, a 1-dot
checkerboard, a grey ramp) and checks the Wi-Fi module (AT and its firmware version). Then a live
screen: a box per button (filled while pressed, thick once seen; "8/8 ALL
OK" when every switch has worked), a note per press, battery voltage and
charging, and the Wi-Fi result. Hold HOME for a second to see the patterns
again. Results also go to USB serial.

HOME + Up / Down steps the display's SPI clock (12.5 MHz down to ~2 MHz) to
find a panel's limit, showing the clock and the frames per second. Two
seconds after the last change it is saved in the settings sector, and the
emulator then asks for that clock instead of its default (each rate lands
on the fastest clk_peri / even divider at or below it, so at the emulator's
266 MHz it can come out a little slower than in the test's 150 MHz). Apart
from that sector it leaves the ROM and save areas of flash alone.

## Test harness (Mac / Linux)

To test welcome screen controls and render a sample LCD frame from
`firmware/`, use the Spleen header generated by CMake. The sample
title is just text. No cartridge or USB connection is needed.

```sh
nix develop "path:$PWD" -c sh -c 'mkdir -p build && python3 tools/mkfont.py "$SPLEEN_BDF" build/font5x8.h && cc -std=c11 -DCATBOY_WELCOME=1 -I src -I build tools/host/welcome_test.c src/ui.c -o build/welcome-test'
build/welcome-test "EXAMPLE" > build/welcome.pbm
build/welcome-test "" > build/welcome-empty.pbm
```

`tools/host/harness.c` runs a ROM with the same emulator core and
widescreen code, driven by a script of button presses, and writes PNG
screenshots of the widened frame. The original 160 columns are marked with
dashed lines. Commands are documented at the top of the file.

```sh
nix develop "path:$PWD" -c sh -c 'cc -O2 -I src -I $PEANUT_GB_PATH tools/host/harness.c src/widescreen.c -o build/harness'
build/harness game.gb script.txt outdir
```

To start from the save on the board (`sram cart.sav` in the script), read
the cart RAM back with picotool (the board must be in BOOTSEL; `-f`
reboots it there):

```sh
nix develop "path:$PWD" -c sh -c 'picotool save -r 100F0000 100F8000 cart.sav -t bin -f; picotool reboot -f'
```

