# Assets not in the repo

Some art is licensed for use in projects but not for redistribution, so it
is never committed (this folder is gitignored apart from this file).  Fetch
it yourself and put it here before building the programs that need it.

| Program | Asset | Get it from | Put it at |
|---|---|---|---|
| `xmas` (Christmas demo) | "One Cat" by bowpixel | https://bowpixel.itch.io/one-cat (Download Now, then "No thanks, just take me to the downloads": `Tile32x32_2.zip`) | `firmware/assets/onecat/Tile32x32_2.zip` |

The build converts it into C tables in the build directory, never in `src/`.
