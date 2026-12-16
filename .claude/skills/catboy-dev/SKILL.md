---
name: catboy-dev
description: Write, build, flash and debug software for the CatBoy handheld (RP2354A + Sharp LS032B7DD02 memory LCD) in this repo - new programs, emulator changes, display/sound/button/battery code, board bring-up. Use whenever a task touches firmware/ or asks to run something on the console.
---

# Developing for CatBoy

Read `AGENTS.md` (repo root) first: pins, flash map, display API, audio,
settings, build commands and known pitfalls are there.  This skill is the
workflow.

## Ground rules

1. **The display is overclocked and per-panel.**  Initialise it with
   `settings_load(); lcd_init(settings_lcd_hz(LCD_BAUD_SAFE));` after putting
   `clk_peri` on `clk_sys`.  Never raise the clock to gain speed; send fewer
   lines instead.  If output is garbled, suspect the clock first
   (`nix run .#lcdspeed`).
2. **Don't clobber the user's data.**  Programs must end below flash offset
   `0x0EE000`; only touch `0x0EF000` (settings) through `storage.c`; never
   write the save (`0x0F0000`) or ROM (`0x100000`) areas unless that's the task.
3. **Never commit ROMs, saves or UF2s.**  Test ROMs: `nix build .#roms`
   (dmg-acid2, libbet).
4. Work from `firmware/` with `path:$PWD` flake refs (they see uncommitted files).

## Loop

1. **Edit** in `firmware/src/`.  New program: add a CMake target like
   `lcdspeed` (see AGENTS.md "Adding a new program"), add its `.uf2` to the
   flake's `installPhase` and a `nix run` app.
2. **Build:** `nix build "path:$PWD#firmware" -o result 2>&1 | grep -iE " error|warning: " -A3`.
   Fix every warning in files you touched.
3. **Flash:** `nix run "path:$PWD#<app>"` (`flash`, `boardtest`, `lcdspeed`,
   ...).  If no board shows up (`ls /dev/cu.usbmodem*` and `picotool info`
   both empty), it's unplugged or hung: ask the user to hold **B** while
   switching on, then retry.  Don't loop on retries.
4. **Verify over USB serial:** find `/dev/cu.usbmodem*`, read with pyserial
   from `nix develop` (output printed before the port opens is lost, so
   print status periodically).  The emulator prints `fps`, game speed,
   timings and a `prof:` line every 2 s.
5. **Drive input from a script** (emulator only): write `b'K' + bytes([mask])`
   every ~50 ms while "held", then `b'K\x00'`.  Masks: A 0x01, B 0x02,
   SELECT 0x04, START 0x08, RIGHT 0x10, LEFT 0x20, UP 0x40, DOWN 0x80.
6. **Check what's drawn** when you can't see the screen: in a throwaway
   build, print the region buffer as hex over serial, render it on the host
   (each 88-hex-char line = one landscape column `x`; bit for `y` is
   `byte[(335 - y) >> 3] >> (7 - ((335 - y) & 7)) & 1`, 1 = white), look at
   the PNG, then restore the source and rebuild.  Never leave debug dumps in.
7. **Hand back** with the real firmware flashed (`nix run .#flash`) unless
   the user wants the new program left on the board, and say which program
   the board is running.

## Display recipes

* Full frame: one `LCD_REGION_BYTES(LCD_W)` buffer, `lcd_region_init`,
  draw with `lcd_region_px`, `lcd_send_async`, `lcd_wait`.
* Smooth animation: two buffers; each tick, if `!lcd_busy()`, draw into the
  idle one and send it.  Keep game logic and sound on a fixed 16.7 ms tick
  and show whatever frames the panel has time for (as the emulator and the
  board test's boot animation do).
* Greys: 4 × 4 Bayer dither on screen coordinates; black when
  `BAYER[x & 3][y & 3] < level` (level = black dots per 16).
* Text: `font5x8.h`, scale by drawing each font pixel as an s × s block.
* Keep content ~3 dots in from the edges and away from the rounded corners
  (the case window trims them).

## When changing the emulator (`src/main.c`)

* Core 0 emulates (budget 16.7 ms per frame at 266 MHz); core 1 renders
  and sends.  Watch `emu ... max` and `prof:` in the stats while
  exercising the change; a game speed below 1.00x means over budget.
* Pokémon widescreen logic lives in `src/widescreen.c`; test it with the
  host harness (`tools/host/harness.c`) before flashing.
* Settings changes: append fields to `settings_t` and keep old flash
  contents valid (0 / 0xFF = unset) in `settings_load()`.
