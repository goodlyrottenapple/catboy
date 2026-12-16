"""
Renders the silkscreen cat (hardware/lib/cat.json) as the boot splash:
firmware/micropython/cat.bin = the LS032's 536 lines x 42 bytes (336 px, MSB = first
pixel, 1 = white), already rotated for the landscape screen, so main.py just
reads it straight into the line buffer.  Ink is drawn black on the white panel.

  uvx --with pillow python firmware/micropython/make_splash.py [preview.png]
"""
import json
import pathlib
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
LW, LH = 536, 336                          # landscape screen
CAT_PX = 316                               # cat height on screen

cat = json.loads((HERE.parent.parent / "hardware" / "lib" / "cat.json").read_text())
img = Image.new("1", (LW, LH), 1)
d = ImageDraw.Draw(img)
tr = lambda pts: [(LW / 2 + x * CAT_PX, LH / 2 + y * CAT_PX) for x, y in pts]
for p in cat["polys"]:
    d.polygon(tr(p["outline"]), fill=0)
    for h in p["holes"]:
        d.polygon(tr(h), fill=1)

# landscape (x, y) -> panel line x, pixel 335 - y  (boardtest.LCD, rot=0)
panel = img.transpose(Image.Transpose.ROTATE_270)  # clockwise: 336 wide x 536 tall, row = x, col = 335 - y
assert panel.size == (336, 536)
(HERE / "cat.bin").write_bytes(panel.tobytes())     # mode "1": MSB first, 42 bytes/row, 1 = white
print("cat.bin: %d bytes" % len(panel.tobytes()))
if len(sys.argv) > 1:
    img.save(sys.argv[1])
