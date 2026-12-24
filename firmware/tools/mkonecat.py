#!/usr/bin/env python3
"""Build-time converter for "One Cat" by bowpixel (https://bowpixel.itch.io/one-cat).

The pack may be used in projects but not redistributed, so it is never in the
repo: put Tile32x32_2.zip or its contents in firmware/assets/onecat/ (see assets/README.md)
and the build runs this to write a C header into the build directory.

  python3 tools/mkonecat.py assets/onecat/Tile32x32_2.zip build/onecat.h

Standard library only (zipfile + a small PNG decoder).  Tile.png has one
animation per row (8 columns of 32x32 frames), in the order of the tags in
CatAnimations.aseprite, which give the animation names and frame counts.
Each pixel becomes '.' (clear) or a grey: ' ' white, '=' lightest, '-' light, '+' dark, '#' black.
"""
import struct
import sys
import zipfile
import zlib
from pathlib import Path

WANT = {                      # C name: aseprite tag
    "IDLE": "Idle 1",
    "WALK": "W_1",
    "JUMP": "J_2",            # crouch, leap, in the air, falling
    "LAND": "J_3",
    "MEOW": "On 2 Legs",      # rears up
    "SIT": "Sit 1",           # the background choir, waiting
    "SING": "Sit 2",          # ... and sitting up tall to sing
}


def png_rgba(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    p, idat, w, h = 8, b"", 0, 0
    while p < len(data):
        n, kind = struct.unpack(">I4s", data[p:p + 8])
        body = data[p + 8:p + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and ctype == 6 and interlace == 0, "expects 8-bit RGBA, not interlaced"
        elif kind == b"IDAT":
            idat += body
        p += 12 + n
    raw, bpp, stride = zlib.decompress(idat), 4, w * 4
    out, prev = bytearray(), bytearray(stride)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b, c = prev[i], prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    return w, h, bytes(out)


def aseprite_tags(d):
    nframes = struct.unpack_from("<H", d, 6)[0]
    off, tags = 128, []
    for _ in range(nframes):
        fsize, _, oldn = struct.unpack_from("<IHH", d, off)
        newn = struct.unpack_from("<I", d, off + 12)[0]
        p = off + 16
        for _ in range(newn or oldn):
            csize, ctype = struct.unpack_from("<IH", d, p)
            if ctype == 0x2018:
                q = p + 6
                nt = struct.unpack_from("<H", d, q)[0]
                q += 10
                for _ in range(nt):
                    fr, to = struct.unpack_from("<HH", d, q)
                    q += 17
                    sl = struct.unpack_from("<H", d, q)[0]
                    tags.append((d[q + 2:q + 2 + sl].decode(), to - fr + 1))
                    q += 2 + sl
            p += csize
        off += fsize
    return tags


def shade(r, g, b, a):
    if a < 128:
        return "."
    if r > g + 40:                            # the orange of the ears
        return "+"
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return "#" if lum < 120 else "-" if lum < 182 else "=" if lum < 230 else " "   # eyes (dark detail): black


source, out = Path(sys.argv[1]), sys.argv[2]
if source.is_dir():
    tile = (source / "Tile.png").read_bytes()
    animations = (source / "CatAnimations.aseprite").read_bytes()
else:
    with zipfile.ZipFile(source) as z:
        tile = z.read("Tile.png")
        animations = z.read("CatAnimations.aseprite")
w, h, px = png_rgba(tile)
tags = aseprite_tags(animations)
rows = {name: (i, n) for i, (name, n) in enumerate(tags)}
frames, table = [], []
for cname, tag in WANT.items():
    row, n = rows[tag]
    table.append((cname, len(frames), n))
    for k in range(n):
        f = []
        for y in range(32):
            line = ""
            for x in range(32):
                i = ((row * 32 + y) * w + k * 32 + x) * 4
                line += shade(*px[i:i + 4])
            f.append(line)
        frames.append((tag, k, f))

with open(out, "w") as f:
    f.write("// generated at build time by tools/mkonecat.py from \"One Cat\" by bowpixel\n")
    f.write("// (https://bowpixel.itch.io/one-cat): may be used, NOT redistributed -- never commit this\n")
    f.write('#pragma once\n#include "pico/platform/sections.h"\n')
    for cname, first, n in table:
        f.write(f"#define OC_{cname} {first}\n#define OC_{cname}_N {n}\n")
    f.write(f"#define OC_FRAMES_N {len(frames)}\n")
    f.write('static const char __in_flash("onecat") OC_FRAMES[OC_FRAMES_N][32][33] = {\n')
    for tag, k, fr in frames:
        f.write(f"    {{   // {tag} {k}\n")
        for line in fr:
            f.write(f'        "{line}",\n')
        f.write("    },\n")
    f.write("};\n")
print(f"{out}: {len(frames)} frames", file=sys.stderr)
