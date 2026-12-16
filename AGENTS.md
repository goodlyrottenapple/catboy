# CatBoy developer guide

For people and coding agents writing software for the CatBoy handheld.
Hardware details are in [docs/](docs/) ([electronics](docs/electronics.md),
[display clock](docs/display-clock.md), [ordering](docs/ordering.md),
[build guide](docs/build-guide.md)); the emulator's internals are in
[firmware/README.md](firmware/README.md).  Claude Code also has a step-by-step
skill for this in [.claude/skills/catboy-dev/SKILL.md](.claude/skills/catboy-dev/SKILL.md).

## The console in one screen

| | |
|---|---|
| MCU | Raspberry Pi **RP2354A**: RP2350A die (2 × Cortex-M33, 520 KB SRAM) + 2 MB stacked QSPI flash, 12 MHz crystal.  Arm cores (the RISC-V cores are unused). |
| Display | **Sharp LS032B7DD02** 3.16" memory LCD, 1 bit per dot, 336 × 536, used **landscape 536 × 336**.  Write-only SPI, keeps its image with no refresh. |
| Input | D-pad, A, B, SELECT, HOME: 8 switches to ground, active low |
| Sound | 20 mm 8 Ω speaker, low-side FET on a PWM pin (one direction only: no negative swing) |
| Power | 1-cell LiPo (~950 mAh), TP4054 charger over USB-C, slide power switch (not readable by firmware) |
| Wi-Fi | optional ESP-12F (ESP8266, AT firmware) on UART1 |
| USB | native USB: CDC serial for logs, picotool for flashing |

### Pins (`firmware/src/board.h`)

| Function | GPIO | Notes |
|---|---|---|
| LCD SCLK / MOSI | 2 / 3 | SPI0 |
| LCD SCS | 4 | chip select, **active high** |
| LCD EXTCOMIN | 6 | needs a 1–10 Hz toggle while on (the driver does it) |
| LCD DISP | 7 | display on; 12 mA drive (1 nF on the line) |
| Up / Down / Left / Right | 16 / 17 / 18 / 19 | active low, enable pull-ups |
| A / B / HOME / SELECT | 12 / 13 / 14 / 11 | active low; **B is also BOOTSEL** at reset |
| Speaker | 20 | PWM2 A; 0 % duty = off (no current) |
| Battery voltage | 29 | ADC3 through a ½ divider |
| Charging | 27 | TP4054 CHRG, open drain, **low = charging** (pull-up) |
| Wi-Fi UART TX / RX | 24 / 25 | UART1, 115200 |
| Wi-Fi EN / IO0 | 8 / 22 | EN high = module on; IO0 high = run from its flash |

### Flash map (`firmware/src/storage.h`)

| Offset | Size | Contents |
|---|---|---|
| `0x000000` | < 952 KiB | your program (must end below `0x0EE000`) |
| `0x0EE000` | 4 KiB | save header (which ROM the save belongs to) |
| `0x0EF000` | 4 KiB | settings (`settings_t`: volume, greys, **display clock**, ...) |
| `0x0F0000` | 64 KiB | cartridge save RAM (up to 32 KiB used) |
| `0x100000` | 1 MiB | Game Boy ROM |

Loading a different program only replaces the first region: the ROM, save
and settings survive, as long as your program stays below `0x0EE000` and
doesn't write the other sectors (except through `settings_store()`).

## The display is overclocked: read this first

Sharp rates SCLK at **1 MHz typical / 2 MHz max**.  CatBoy runs it at
**8.33 MHz by default** (`LCD_BAUD_SAFE`, `firmware/src/lcd.h`), and **every
panel has a different limit** before artefacts appear (one unit was clean at
12.5 MHz, two later batches only up to 9.38 MHz).  Consequences for your code:

* Call `lcd_init(settings_lcd_hz(LCD_BAUD_SAFE))` after `settings_load()`, so
  a clock saved for this panel by the board test is honoured.
* Never hard-code a faster clock.  If you need more frames per second, send
  fewer lines (partial updates), not a faster clock.
* A full frame at 8.33 MHz is ~23 ms (~40 fps max); budget for it.
* Garbled output (speckles, shifted lines, noise) usually means the clock is
  too fast for that panel.  Try `nix run .#lcdspeed` (sweeps 2 -> 12.5 MHz)
  before suspecting the FPC cable or your code.
* SPI rates are `clk_peri / even divider`, rounded *down*.  The SDK leaves
  `clk_peri` on the 48 MHz USB PLL (only 12 or 24 MHz possible): put it on
  `clk_sys` first, as every program here does:
  ```c
  clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, clock_get_hz(clk_sys));
  ```
  Changing `clk_sys` later changes the SPI rate: set clocks first, then `lcd_init`.

## Display programming (`firmware/src/lcd.h`)

* Coordinates: landscape `(x, y)`, `x` 0..535 left to right, `y` 0..335 top
  to bottom.  On the wire each landscape column `x` is one panel *line*.
* A **region buffer** holds panel lines `first .. first+n-1`, already in wire
  format (44 bytes per line + 2 trailing bytes): `LCD_REGION_BYTES(n)`,
  2-byte aligned.  `lcd_region_init(buf, first, n)` fills headers and white;
  `lcd_region_px(buf, first, x, y, white)` sets a dot; `lcd_region_px_get` reads one.
* `lcd_send_async(buf, n)` starts the DMA and returns; `lcd_busy()` /
  `lcd_wait()` before touching that buffer again.  Use two buffers to draw
  one while the other is sent.
* Partial update: a region of only the columns that changed (`first` = the
  first changed `x`) sends proportionally faster.
* 1 bit per dot: **1 = white**.  Greys are a 4 × 4 ordered dither (see
  `BAYER` in `main.c` / `boardtest.c`); the emulator maps the 4 Game Boy
  shades to black-dot counts per 16 via `GREY_LEVELS` in `ui.c`.
* The case window trims about 1–2 dots on each side and has rounded corners
  (11.8-dot radius); keep text a few dots in from the edges.  The emulator
  blanks the corners (`corners()` in `main.c`).
* The panel keeps its image with no CPU involvement; the driver toggles
  EXTCOMIN from a timer.  An idle program can just sleep.
* `src/xmas.c` is a compact example of a whole program: shapes painted
  once into packed bitmaps, a static background copied each frame, two
  buffers sent alternately, and a sample-level synth on a fixed 16.7 ms tick.
  `boot_anim_play()` (`bootanim.h`) gives any program the CAT BOY intro.
* Text: `font5x8.h` (Spleen 5×8, generated at build time):
  `FONT[c - 32][row] >> (7 - col) & 1`, `FONT_W` × `FONT_H`.

## Other APIs

* **Buttons:** `gpio_init` + `gpio_pull_up`, pressed = `!gpio_get(pin)`.  HOME
  is the only "system" button: the emulator uses a tap as START and a hold
  as the menu.  Holding **B** while the chip resets enters BOOTSEL.
* **Sound** (`audio.h`): `audio_init()`, then each 16.74 ms frame either
  `audio_frame(stereo_int16, 548, volume)` (interleaved L/R at ~32.7 kHz) or,
  for simple effects, `audio_note(freq, amp, delay_ms, len_ms, decay_ms)` +
  `audio_synth_frame(volume)`.  `audio_pause()` stops it.  Volume 0..10
  (`settings.volume`).  The output rides on a bias that follows the
  envelope, because the speaker can only be pulled one way.  For a quick
  beep without the DMA player, drive GPIO20 as plain PWM (`boardtest.c`
  `tone()`), always ending at 0 % duty.
* **Battery** (`battery.h`): `battery_volts()`, `battery_percent(v)`
  (resting-voltage estimate), `battery_charging()` (CHRG low).  CHRG can't
  tell "full" from "no USB", and the power switch can't be read; see the
  charging screen in `main.c` for how the emulator infers state.
* **Settings** (`storage.h`): `settings_load()`, edit `settings`,
  `settings_store()` (writes only if changed).  New fields go on the end of
  `settings_t` (the sector is 4 KiB); flash written by an older build reads
  `0xFF` there, so treat that (and `0`) as "not set" in `settings_load()`.
* **Writing flash:** `storage.c` wraps `flash_safe_execute`.  If core 1 is
  running, it must call `flash_safe_execute_core_init()` first.
* **USB serial:** `stdio_init_all()` and `printf`.  Output before the host
  opens the port is lost; print status periodically.
* **Wi-Fi:** see `wifi_test()` in `boardtest.c` (EN high, wait for `ready`,
  `AT`, `AT+GMR`).  The modules ship AT 1.1.0 (old); large transfers need
  small chunks with acknowledgements (no hardware flow control).

## Build, flash, debug

Everything builds with Nix (Pico SDK 2.3.1, arm-none-eabi gcc, picotool)
from `firmware/`.  Use `path:` flake refs so uncommitted files are seen:

```sh
cd firmware
nix build "path:$PWD#firmware" -o result    # result/{gb,boardtest,lcdspeed}.uf2
nix develop "path:$PWD"                     # shell with cmake, ninja, picotool, PICO_SDK_PATH
nix run "path:$PWD#flash"                   # emulator
nix run "path:$PWD#boardtest"               # board test
nix run "path:$PWD#lcdspeed"                # display clock sweep
nix run "path:$PWD#xmas"                    # Christmas demo (a good example program)
nix run "path:$PWD#rom" -- game.gb          # a ROM into 0x100000 (yours; never commit ROMs)
nix run "path:$PWD#keys"                    # drive the emulator from the Mac keyboard over USB
```

* `picotool load -f -x prog.uf2` reboots a running CatBoy program into
  BOOTSEL by itself (the SDK's USB reset interface), loads, and runs.  A
  blank or crashed board: hold **B** while powering on or pressing RESET.
* Logs: open `/dev/cu.usbmodem*` at any baud (`python3 -m serial.tools.miniterm`
  in `nix develop`, or pyserial in a script).  The emulator prints fps,
  timing and a `prof:` breakdown every 2 s.
* The emulator also accepts `'K' + mask` over USB serial as button input
  (JOYPAD_* bits: A 0x01, B 0x02, SELECT 0x04, START 0x08, RIGHT 0x10,
  LEFT 0x20, UP 0x40, DOWN 0x80; released after 0.5 s without a refresh),
  so you can drive it from a script without touching the board.
* No hardware?  `firmware/tools/host/harness.c` runs the emulator core and
  widescreen code on the host from a button script and writes PNGs.
* To check what a program actually draws, dump the region buffer over
  serial as hex and render it on the host (that's how the charging screen
  was verified).

### Adding a new program

Copy the pattern of `boardtest` / `lcdspeed` in `firmware/CMakeLists.txt`:

```cmake
add_executable(mygame src/mygame.c src/lcd.c src/battery.c src/storage.c ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h)
target_include_directories(mygame PRIVATE src ${CMAKE_CURRENT_BINARY_DIR})
target_link_libraries(mygame pico_stdlib pico_flash hardware_flash hardware_spi hardware_dma hardware_pwm hardware_adc hardware_clocks)
pico_enable_stdio_usb(mygame 1)
pico_enable_stdio_uart(mygame 0)
pico_add_extra_outputs(mygame)
```

then add the `.uf2` to the flake's `installPhase` and an app like `lcdspeed`.
The board file is `firmware/boards/catboy.h` (`PICO_BOARD catboy`, set
globally in `CMakeLists.txt`).  Skeleton:

```c
#include "board.h"
#include "lcd.h"
#include "storage.h"
#include "hardware/clocks.h"
#include "pico/stdlib.h"

static uint8_t fb[LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));

int main(void) {
    stdio_init_all();
    clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, clock_get_hz(clk_sys));
    settings_load();
    lcd_init(settings_lcd_hz(LCD_BAUD_SAFE));   // honour the panel's saved clock
    for (;;) {
        lcd_region_init(fb, 0, LCD_W);           // white
        for (int x = 100; x < 436; x++)
            lcd_region_px(fb, 0, x, 168, false); // a black line
        lcd_send_async(fb, LCD_W);
        lcd_wait();
        sleep_ms(100);
    }
}
```

## Performance notes

* The emulator runs the CPU at **266 MHz** (core at 1.20 V) and from RAM
  (`copy_to_ram`); other programs run at the SDK default 150 MHz from flash
  unless they change it.  Over 150 MHz, raise the core voltage first
  (`set_clock()` in `main.c`) and keep the flash clock ≤ 75 MHz.
* Peanut-GB costs ~0.57 µs per Game Boy instruction at 266 MHz; a frame
  with no HALT is ~13 ms of the 16.7 ms budget.  Core 1 renders and sends
  the display in parallel.
* Reading flash through XIP is cached (16 KiB); random access to large
  data in flash is slower than SRAM.

## Pitfalls we hit

* **Garbled screen = clock too fast for that panel** (see above), not
  necessarily a bad cable.
* ADC pin: `adc_gpio_init` disables the digital input (RP2350 erratum E9).
  The first readings after power-up read low while the divider's capacitor
  settles: discard ~200 ms of samples before trusting VBAT.
* While charging, VBAT reads ~0.1 V high (the charge current); a percentage
  from it jumps to 100 % early.
* Reset reason: `powman_hw->chip_reset` (POR / BOR vs watchdog vs RUN pin)
  tells a real power-up from a flash or RESET.
* The speaker FET only pulls one way; leave PWM at 0 % when silent or it
  wastes battery (the series resistors make a stuck-on output safe).
* Don't put Game Boy ROMs or saves in the repo (`.gitignore` blocks
  `*.gb`, `*.gbc`, `*.sav`, `*.uf2`).

## Repository layout

```
hardware/   PCB generated from Python (layout.py = dimensions, circuit.py = parts)
case/       OpenSCAD enclosure (enclosure.scad), jigs, exported STLs
firmware/   C firmware + Nix flake: src/main.c (emulator), src/boardtest.c,
            src/lcdspeed.c, src/xmas.c (demo: drawing, synth, input),
            src/bootanim.c (CAT BOY logo for any program),
            src/{lcd,audio,battery,storage,ui,widescreen}.c
            tools/ (keys.py, mkfont.py, mklogo.py, host harness),
            micropython/ (original bring-up scripts)
docs/img/   renders
```
