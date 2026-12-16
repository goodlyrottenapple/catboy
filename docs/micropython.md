# 🐍 Bring-up with MicroPython

The original bring-up tools, from before the C firmware. Kept for reference.

A blank board boots into the USB bootloader (an `RP2350` drive appears).  Copy
MicroPython's **SEEED_XIAO_RP2350** UF2 onto it (micropython.org/download):
same RP2350A, 12 MHz crystal and **2 MB** flash as the RP2354A.  Don't use the
Pico 2 build: it assumes 4 MB, and its filesystem would wrap round onto the
firmware.  On a Mac laptop, approve the "allow accessory" prompt when it
reboots as MicroPython.  Then:

The C firmware (`firmware/`) has its own board test (`nix run .#boardtest`,
see [firmware/README.md](../firmware/README.md)); the MicroPython scripts below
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
