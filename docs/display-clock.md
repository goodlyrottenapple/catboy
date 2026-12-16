# ⚡ Display clock (overclocked)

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
