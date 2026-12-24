{
  description = "CatBoy: a Game Boy emulator (Peanut-GB) for a handheld with an RP2354A and a Sharp LS032B7DD02 memory LCD";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    peanut-gb = {
      url = "github:deltabeard/Peanut-GB";
      flake = false;
    };
  };

  outputs = { self, nixpkgs, peanut-gb }:
    let
      systems = [ "aarch64-darwin" "x86_64-darwin" "aarch64-linux" "x86_64-linux" ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});

      toolsFor = pkgs: rec {
        pico-sdk = pkgs.pico-sdk.override { withSubmodules = true; };   # tinyusb for USB stdio
        python = pkgs.python3.withPackages (ps: [ ps.pyserial ps.pygame ]);   # tools/keys.py
        buildInputs = [ pkgs.gcc-arm-embedded pkgs.cmake pkgs.ninja pkgs.picotool pkgs.python3 ];
        env = {
          PICO_SDK_PATH = "${pico-sdk}/lib/pico-sdk";
          PEANUT_GB_PATH = "${peanut-gb}";
          PICOTOOL_CMAKE_DIR = "${pkgs.picotool}/lib/cmake/picotool";
          SPLEEN_BDF = "${pkgs.spleen}/share/fonts/misc/spleen-5x8.bdf";   # menu font, BSD-2-Clause
        };
      };

      # free test ROMs, pinned by hash
      romsFor = pkgs: pkgs.linkFarm "gb-test-roms" [
        {
          name = "dmg-acid2.gb";              # PPU test image, MIT, Matt Currie
          path = pkgs.fetchurl {
            url = "https://github.com/mattcurrie/dmg-acid2/releases/download/v1.0/dmg-acid2.gb";
            hash = "sha256-Rk4Ut9Quf+6gt+3kK+cHHciJE/dbn/pEQplCS2PR3/E=";
          };
        }
        {
          name = "libbet.gb";                 # "Libbet and the Magic Floor", zlib, Damian Yerrick
          path = pkgs.fetchurl {
            url = "https://github.com/pinobatch/libbet/releases/download/v0.08/libbet.gb";
            hash = "sha256-NgdBIDHIKHz4eCmc6W5YHoW4Ut3nA4BjQ7lVdvo/8ak=";
          };
        }
      ];
    in
    {
      packages = forAll (pkgs:
        let t = toolsFor pkgs; in
        rec {
          firmware = pkgs.stdenvNoCC.mkDerivation ({
            pname = "catboy";
            version = "0.1";
            src = nixpkgs.lib.cleanSourceWith {
              src = ./.;
              filter = path: type:
                let b = baseNameOf path; in
                !(builtins.elem b [ "build" "roms" "result" "micropython" ]) && nixpkgs.lib.cleanSourceFilter path type;
            };
            nativeBuildInputs = t.buildInputs;
            dontUseCmakeConfigure = true;
            buildPhase = ''
              cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
              cmake --build build
            '';
            installPhase = ''
              mkdir -p $out
              cp build/gb.uf2 build/gb.elf build/gb.bin build/boardtest.uf2 build/lcdspeed.uf2 $out/
              if [ -f build/xmas.uf2 ]; then  # only with local One Cat sprites
                cp build/xmas.uf2 build/welcome.uf2 build/welcome.elf build/welcome.bin $out/
              fi
            '';
          } // t.env);
          roms = romsFor pkgs;
          default = firmware;
        });

      # nix run .#flash            build + load the firmware (reboots the board into BOOTSEL itself
      #                            once this firmware runs; the first time, enter BOOTSEL by hand)
      # nix run .#rom -- game.gb   load a ROM at flash offset 1 MiB
      # nix run .#keys             play from the Mac keyboard over USB, shows the board's output
      # nix run .#boardtest        test a freshly assembled board (display, buttons, speaker, battery, Wi-Fi)
      # nix run .#lcdspeed         cycle the display's SPI clock 2 -> 12.5 MHz to find a panel's limit
      # nix run .#xmas             Christmas demo: boot logo, QR code to the repo, singing cats
      # nix run .#welcome          choose the Christmas demo or the installed Game Boy cartridge at boot
      apps = forAll (pkgs:
        let
          fw = self.packages.${pkgs.stdenv.hostPlatform.system}.firmware;
          app = name: text: {
            type = "app";
            program = "${pkgs.writeShellApplication { inherit name text; runtimeInputs = [ pkgs.picotool ]; }}/bin/${name}";
          };
          oneCatApp = name: app "gb-${name}" ''
            if [ ! -f ${fw}/${name}.uf2 ]; then
              echo "${name} wasn't built: put Tile32x32_2.zip or its contents from https://bowpixel.itch.io/one-cat" >&2
              echo "in firmware/assets/onecat/ (see assets/README.md) and use a path: flake ref" >&2
              exit 1
            fi
            picotool load -f -x ${fw}/${name}.uf2
          '';
        in
        {
          flash = app "gb-flash" ''
            picotool load -f -x ${fw}/gb.uf2
          '';
          boardtest = app "gb-boardtest" ''
            picotool load -f -x ${fw}/boardtest.uf2   # a blank board is already in BOOTSEL
          '';
          xmas = oneCatApp "xmas";
          welcome = oneCatApp "welcome";
          lcdspeed = app "gb-lcdspeed" ''
            picotool load -f -x ${fw}/lcdspeed.uf2
          '';
          keys = app "gb-keys" ''
            exec ${(toolsFor pkgs).python}/bin/python ${./tools/keys.py} "$@"
          '';
          rom = app "gb-rom" ''
            [ $# -eq 1 ] || { echo "usage: nix run .#rom -- game.gb" >&2; exit 1; }
            size=$(wc -c < "$1")
            [ "$size" -le 1048576 ] || { echo "ROM is $size bytes; max 1 MiB" >&2; exit 1; }
            picotool load -f -o 0x10100000 -t bin "$1"   # -f: reset running firmware into BOOTSEL, and back after
            sleep 2
            if picotool info >/dev/null 2>&1; then picotool reboot; fi   # was already in BOOTSEL: start it
          '';
        });

      devShells = forAll (pkgs:
        let t = toolsFor pkgs; in
        {
          # the keys tool's python (pyserial + pygame) is the shell's python3
          default = pkgs.mkShell ({ packages = (pkgs.lib.remove pkgs.python3 t.buildInputs) ++ [ t.python ]; } // t.env);
        });
    };
}
