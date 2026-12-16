#!/usr/bin/env python3
"""Draws the CAT BOY boot wordmark as a pixel-art SVG for the README.

Reads the letterforms straight from the firmware (LOGO_BITS / LOGO_X in
firmware/src/ui.c, made by firmware/tools/mklogo.py), so the README logo is
exactly the one the console shows at power-on.  Each letter gets its own
colour, mid-tone so it reads on light and dark backgrounds, over a one-pixel
drop shadow.

  python3 docs/tools/make_logo_svg.py   # -> docs/img/catboy_logo.svg
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
src = (ROOT / "firmware" / "src" / "ui.c").read_text()
LW = int(re.search(r"#define LOGO_LW (\d+)", src).group(1))
H = int(re.search(r"#define LOGO_H (\d+)", src).group(1))
W = int(re.search(r"#define LOGO_W (\d+)", src).group(1))
xs = [int(v) for v in re.search(r"LOGO_X\[LOGO_LETTERS\] = \{([^}]*)\}", src).group(1).split(",")]
body = re.search(r"LOGO_BITS\[LOGO_LETTERS\]\[LOGO_H\] = \{(.*?)\n\};", src, re.S).group(1)
letters = [[int(v, 0) for v in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", blk)]
           for blk in re.findall(r"\{([^{}]*)\}", body)]
assert len(letters) == len(xs) and all(len(l) == H for l in letters), "LOGO_BITS layout changed"

COLOURS = ["#8e5bd6", "#e0475b", "#1fa88f", "#f0a030", "#3d7be0", "#e0559f"]   # C A T  B O Y
SHADOW = "#6b6b7a"
PAD = 2

def runs(bits):
    """(x, y, length) runs of set pixels for one letter, x from the left of its box."""
    out = []
    for y, row in enumerate(bits):
        x = 0
        while x < LW:
            if row >> (LW - 1 - x) & 1:
                x1 = x
                while x1 < LW and row >> (LW - 1 - x1) & 1:
                    x1 += 1
                out.append((x, y, x1 - x))
                x = x1
            else:
                x += 1
    return out

def rects(dx, dy, fill, opacity=1.0):
    parts = [f'<g fill="{fill}" fill-opacity="{opacity}">']
    for i, bits in enumerate(letters):
        for x, y, n in runs(bits):
            parts.append(f'<rect x="{xs[i] + x + dx + PAD}" y="{y + dy + PAD}" width="{n}" height="1"/>')
    parts.append("</g>")
    return "".join(parts)

svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W + 2 * PAD + 1} {H + 2 * PAD + 1}" '
       f'width="{(W + 2 * PAD + 1) * 5}" height="{(H + 2 * PAD + 1) * 5}" shape-rendering="crispEdges" '
       f'role="img" aria-label="CAT BOY">',
       rects(1, 1, SHADOW, 0.45)]
for i, bits in enumerate(letters):
    svg.append(f'<g fill="{COLOURS[i % len(COLOURS)]}">')
    for x, y, n in runs(bits):
        svg.append(f'<rect x="{xs[i] + x + PAD}" y="{y + PAD}" width="{n}" height="1"/>')
    svg.append("</g>")
svg.append("</svg>")
out = ROOT / "docs" / "img" / "catboy_logo.svg"
out.write_text("".join(svg) + "\n")
print(out.relative_to(ROOT), f"{W}x{H} px, {len(letters)} letters")
