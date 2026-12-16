#!/bin/sh
# Renders the images the docs use (docs/img/), in the printed unit's colours.
#   case/render.sh            (needs openscad; kicad_exploded needs case/board/board_full.stl,
#                              written by hardware/check_fit.py)
set -e
cd "$(dirname "$0")"
OUT=../docs/img
openscad --colorscheme=Tomorrow -o $OUT/front.png --imgsize=900,900 --projection=o --camera=43.784,-45.5,0,0,0,0,300 -D 'part="closed"' enclosure.scad
openscad --colorscheme=Tomorrow -o $OUT/exploded.png --imgsize=1000,900 --camera=43.784,-45.5,0,55,0,25,300 -D 'part="exploded"' enclosure.scad
if [ -f board/board_full.stl ]; then
    # turned over (kicad_exploded_back) so the light falls on the back cover
    openscad --colorscheme=Tomorrow -o $OUT/kicad_exploded.png --imgsize=1600,1200 --camera=43.784,45.5,4,55,0,200,330 -D 'part="kicad_exploded_back"' enclosure.scad
else
    echo "skipped kicad_exploded.png: no board/board_full.stl (run hardware/check_fit.py)" >&2
fi
