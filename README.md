<p align="center">
  <img src="docs/img/catboy_logo.svg" alt="CAT BOY" width="620">
</p>

<p align="center">
  <b>A pocket handheld with a Sharp memory LCD that plays Game Boy games.</b><br>
  🐈 RP2354A · 🖥️ 3.16" memory LCD · 🔋 LiPo + USB-C · 🔊 speaker · 📶 optional Wi-Fi
</p>

<p align="center">
  <img src="docs/img/front.png" alt="CatBoy front render" width="300">
  <img src="docs/img/exploded.png" alt="CatBoy exploded: front shell, caps, board" width="300">
  <img src="docs/img/kicad_exploded.png" alt="CatBoy exploded: board and back cover" width="300">
</p>

CatBoy is a small Playdate-inspired handheld built around the **Sharp
LS032B7DD02** reflective memory LCD (536 × 336, no backlight, readable in
sunlight) and a **Raspberry Pi RP2354A**.  Its firmware is a Game Boy
emulator.  The PCB, the 3D-printed case and the firmware are all generated
from code in this repo.

## ✨ Features

* 🎮 **Game Boy (DMG) emulation** at full speed (Peanut-GB core), with
  ordered-dither greys in four styles
* 🌄 **Widescreen Pokémon Red/Blue**: 35 extra columns each side, drawn from
  the game's own map data, NPCs included
* 🔊 **Sound** through a little 20 mm speaker, with a volume slider
  (SELECT + Up/Down)
* 💾 **Saves** written to flash, a settings menu (hold HOME) and 2× / max
  fast-forward
* 🐱 **CAT BOY boot animation** with a chime (that's the logo above, straight
  from the firmware)
* 🔋 **Battery badge** and a charging screen when plugged in switched off
* 🧪 **Board test** for freshly assembled units: display, speaker, buttons,
  battery, Wi-Fi
* ⚡ **Overclocked display**, tuned per panel (see below)
* 🎄 **Christmas demo**: a cat to walk, jump and meow in the snow, a cat
  choir for Jingle Bells and a QR code to this repo. The optional welcome
  screen lets you choose **Merry Christmas** or your Game Boy cartridge
  at boot. Both the demo and the welcome screen need the free "One Cat"
  sprites. See `firmware/assets/README.md`.

## 🚀 Quick start

You need [Nix](https://nixos.org/download) (it fetches the Pico SDK,
compiler and picotool) and a CatBoy on USB.

```sh
cd firmware
nix run "path:$PWD#boardtest"              # 🧪 new board? test it first
nix run "path:$PWD#flash"                  # 🎮 the emulator
nix run "path:$PWD#rom" -- game.gb         # 💾 your own ROM (up to 1 MiB)
nix run "path:$PWD#xmas"                   # 🎄 the Christmas demo
nix run "path:$PWD#welcome"                # choose the demo or emulator at boot
```

A blank board starts in its USB bootloader by itself.  To force it, hold
**B** while switching on.  ROMs are not included: use dumps of cartridges
you own (`nix build .#roms` fetches two free test ROMs).

## ⚡ About that display

Sharp rates the panel's serial clock at **2 MHz**.  CatBoy runs it at
**8.33 MHz** to reach ~40 frames a second, and **every panel has its own
limit** before the picture breaks up (one was clean at 12.5 MHz, two later
batches only at 9.38 MHz).  The board test lets you step the clock with
HOME + Up/Down and saves it per console.  Details and how to measure:
[docs/display-clock.md](docs/display-clock.md).

## 📚 Documentation

| | |
|---|---|
| 🤖 [AGENTS.md](AGENTS.md) | **Writing software for CatBoy**: pins, display, sound and settings APIs, flash map, build and debug loop (for people and coding agents) |
| 🎮 [firmware/README.md](firmware/README.md) | How the emulator works: widescreen, rendering, sound, saves, menu |
| ⚡ [docs/display-clock.md](docs/display-clock.md) | The overclocked display and per-panel clock |
| 🔌 [docs/electronics.md](docs/electronics.md) | Parts, GPIO map, power, reset/boot, Wi-Fi, display notes |
| 🛒 [docs/ordering.md](docs/ordering.md) | JLCPCB and Digi-Key orders, checks before ordering boards |
| 🧩 [docs/build-guide.md](docs/build-guide.md) | Printing the case and putting a CatBoy together |
| 🛠️ [docs/hardware-pipeline.md](docs/hardware-pipeline.md) | Regenerating the PCB, case and fab files from code |
| 🐍 [docs/micropython.md](docs/micropython.md) | The original MicroPython bring-up tools |

## 🗂️ What's where

```
hardware/   🔌 PCB, generated from Python (layout.py = dimensions, circuit.py = parts)
case/       🧩 OpenSCAD enclosure + jigs, printable STLs in case/stl/
firmware/   🎮 C firmware (Pico SDK + Nix): emulator, board test, display sweep
docs/       📚 guides and renders
```

## 📜 Licence

MIT (see [LICENSE](LICENSE)), hardware and case files included.  Third-party
parts keep their own terms: Peanut-GB and minigb_apu (MIT, fetched by the
Nix flake), the Spleen font (BSD-2-Clause, generated at build time), the
LCSC/EasyEDA footprints and 3D models in `hardware/lib/`, and Raspberry Pi's
RP2350 reference layout (`hardware/lib/rp2350_ref.json`, `rpi.pretty`).
The Christmas demo's cat is "One Cat" by
[bowpixel](https://bowpixel.itch.io/one-cat), whose licence allows use but not
redistribution, so it is **not in this repo**: download it yourself into
`firmware/assets/onecat/` (see [firmware/assets/README.md](firmware/assets/README.md))
and the build converts it.  The meows are CC0 recordings from freesound.org by
skymary, Lukey1028, PolterKaist and escobarrb26 (`firmware/src/xmas_meows.h`).
No Game Boy ROMs are included.
