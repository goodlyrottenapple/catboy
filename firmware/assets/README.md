# Assets not in the repo

Some art is licensed for use in projects but not for redistribution, so it
is never committed (this folder is gitignored apart from this file).  Fetch
it yourself and put it here before building the programs that need it.

| Program | Asset | Get it from | Put it at |
|---|---|---|---|
| `xmas` and `welcome` | "One Cat" by bowpixel | https://bowpixel.itch.io/one-cat (Download Now, then "No thanks, just take me to the downloads": `Tile32x32_2.zip`) | `firmware/assets/onecat/Tile32x32_2.zip` |

You can also extract the archive. With both `firmware/assets/onecat/Tile.png`
and `firmware/assets/onecat/CatAnimations.aseprite` present, the build uses
those files in preference to the ZIP. Keep the artwork local.

Use `nix run "path:$PWD#welcome"` from `firmware/` to get the welcome screen
with both programs. A `path:` reference includes the Git-ignored art.
`nix run "path:$PWD#xmas"` installs only the standalone Christmas demo.
`nix run "path:$PWD#flash"` always installs the emulator alone.
The build generates the sprite tables in the build directory.
