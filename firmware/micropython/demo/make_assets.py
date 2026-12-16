"""
Assets for the non-interactive "what a Game Boy RPG would look like" mockup
(firmware/micropython/demo/demo.py).  All art is original: a town, a hooded cat walking
around, tall grass, an encounter and a battle against MOSSLET, with the
silkscreen cat (hardware/lib/cat.json) as the player's creature.

Everything is drawn at Game Boy resolution in its 4 shades and scaled 2x the
way an emulator would show it here: each GB pixel becomes a 2x2 block holding
0, 1, 2 or 4 black dots.  The screen shows 268 x 168 GB pixels (a widescreen
view; the Game Boy's own is 160 x 144).

Outputs (in firmware/micropython/demo/assets/), all pre-rotated to the panel's line order
(boardtest.LCD, rot=0) so the board only copies bytes:
  map.bin      the town, 1024 x 768 screen px, 97 bytes per panel line (one spare)
  battle.bin   the battle background, a full frame (536 lines x 42 bytes)
  spr_*.bin    sprites: mask then ink, each (h/8 rounded up) x w bytes
  sprites.json sprite sizes

  uvx --with pillow --with numpy python firmware/micropython/demo/make_assets.py [preview_dir]
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "assets"
OUT.mkdir(exist_ok=True)
T = 9                                       # transparent "shade" in sprite images
PREVIEW = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None

# 2x2 dot patterns (1 = white) for shades 0 white, 1 light, 2 dark, 3 black
PAT = {0: ((1, 1), (1, 1)), 1: ((0, 1), (1, 1)), 2: ((0, 1), (1, 0)), 3: ((0, 0), (0, 0))}


def to_screen(a):
    """GB shade array (h, w) -> (ink 2h x 2w, 1 = white; mask, 1 = opaque)."""
    a = np.asarray(a)
    h, w = a.shape
    ink = np.ones((2 * h, 2 * w), np.uint8)
    for s, p in PAT.items():
        m = a == s
        for dy in range(2):
            for dx in range(2):
                ink[dy::2, dx::2][m] = p[dy][dx]
    mask = np.repeat(np.repeat((a != T).astype(np.uint8), 2, 0), 2, 1)
    return ink, mask


def panel_bytes(img01, pad_bits=0):
    """Landscape 0/1 array -> panel orientation (clockwise), MONO MSB first, rows padded to bytes."""
    p = np.rot90(np.asarray(img01), -1)     # clockwise: panel row = x, panel col = H-1-y
    if pad_bits:
        p = np.hstack([p, np.ones((p.shape[0], pad_bits), np.uint8)])
    return Image.fromarray((p * 255).astype(np.uint8)).convert("1").tobytes()


def shades(w, h, fill=0):
    im = Image.new("L", (w, h), fill)
    return im, ImageDraw.Draw(im)


def preview(name, a01, scale=1):
    if PREVIEW:
        PREVIEW.mkdir(exist_ok=True, parents=True)
        im = Image.fromarray((np.asarray(a01) * 255).astype(np.uint8))
        im.resize((im.width * scale, im.height * scale), Image.NEAREST).save(PREVIEW / f"{name}.png")


# ------------------------------------------------------------------ tiles (16 x 16 GB px)
def tile(fn):
    im, d = shades(16, 16)
    fn(im, d)
    return np.asarray(im)


def t_grass(im, d):
    for x, y in ((2, 3), (10, 2), (6, 9), (13, 12), (1, 13)):
        for p in ((x, y), (x + 2, y), (x + 1, y + 1)):
            d.point(p, 1)


def t_tall(im, d):
    d.rectangle((0, 0, 15, 15), 1)
    for bx, by in ((0, 1), (8, 1), (4, 9), (12, 9)):
        d.line((bx, by + 6, bx + 1, by), 3)
        d.line((bx + 1, by, bx + 3, by + 6), 3)
        d.line((bx + 3, by + 6, bx + 5, by + 1), 3)
        d.line((bx + 2, by + 6, bx + 4, by + 6), 2)


def t_path(im, d):
    d.rectangle((0, 0, 15, 15), 1)
    for p in ((3, 4), (11, 2), (7, 10), (13, 13), (2, 12), (9, 6)):
        d.point(p, 0)


def t_tree(im, d):
    d.ellipse((1, 0, 14, 12), 2, 3)
    d.ellipse((4, 2, 8, 5), 1)
    d.point((10, 4), 1); d.point((6, 8), 1); d.point((11, 8), 1)
    d.rectangle((6, 12, 9, 15), 3)
    d.point((7, 13), 2)


def t_water(im, d):
    d.rectangle((0, 0, 15, 15), 2)
    for x, y in ((2, 3), (9, 7), (3, 12), (11, 14)):
        d.line((x, y + 1, x + 1, y, x + 3, y, x + 4, y + 1), 0)


def t_flower(im, d):
    t_grass(im, d)
    for cx, cy in ((5, 6), (11, 11)):
        for dx, dy in ((0, -2), (0, 2), (-2, 0), (2, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
            d.point((cx + dx, cy + dy), 3)
        d.point((cx, cy), 2)


def t_fence(im, d):
    t_grass(im, d)
    d.rectangle((0, 5, 15, 6), 3); d.rectangle((0, 10, 15, 11), 3)
    for x in (2, 12):
        d.rectangle((x, 3, x + 1, 14), 3)
        d.point((x, 3), 2)


def t_sign(im, d):
    t_grass(im, d)
    d.rectangle((7, 9, 8, 15), 3)
    d.rectangle((2, 2, 13, 9), 0, 3)
    for y in (4, 6):
        d.line((4, y, 11, y), 2)


TILES = {".": tile(t_grass), "w": tile(t_tall), "p": tile(t_path), "T": tile(t_tree), "~": tile(t_water),
         "f": tile(t_flower), "=": tile(t_fence), "s": tile(t_sign), "H": tile(lambda im, d: None)}

def town():
    """32 x 24 tiles.  House at (11..13, 5..7), door (12, 7); the demo walks (12, 8) -> (12, 14) -> (21, 14) -> (21, 12)."""
    g = [["." for _ in range(32)] for _ in range(24)]
    for y in range(24):
        for x in range(32):
            if y < 2 or y > 20 or x < 3 or x > 28:
                g[y][x] = "T"
    def put(c, *cells):
        for x, y in cells:
            g[y][x] = c
    put("H", *[(x, y) for x in range(11, 14) for y in range(5, 8)])
    put("p", *[(12, y) for y in range(8, 15)], *[(x, 14) for x in range(13, 19)])
    put("w", *[(x, y) for x in range(19, 26) for y in range(10, 17)])
    put("~", *[(x, y) for x in range(5, 9) for y in range(10, 14)])
    put("=", *[(x, 8) for x in range(4, 8)])
    put("s", (13, 9))
    put("f", (11, 8), (13, 8), (6, 7), (15, 7), (5, 3), (24, 3), (13, 17), (23, 18), (5, 19))
    put("T", (4, 4), (5, 4), (20, 4), (21, 4), (19, 6), (8, 15), (7, 16), (8, 16), (15, 18), (16, 18), (26, 9))
    return ["".join(r) for r in g]


TOWN = town()


def house():
    im, d = shades(48, 48)
    d.polygon(((2, 20), (8, 2), (40, 2), (46, 20)), 2, 3)          # roof
    for y in range(6, 20, 4):
        d.line((4 + (20 - y) // 3, y, 44 - (20 - y) // 3, y), 3)
    d.rectangle((33, 0, 38, 6), 1, 3)                                 # chimney
    d.rectangle((4, 20, 43, 47), 0, 3)                                # walls
    d.line((4, 22, 43, 22), 1)
    for x in (8, 32):                                                 # windows
        d.rectangle((x, 27, x + 8, 35), 1, 3)
        d.line((x + 4, 27, x + 4, 35), 3); d.line((x, 31, x + 8, 31), 3)
    d.rectangle((19, 30, 28, 47), 3)                                  # door
    d.point((26, 39), 0)
    return np.asarray(im)


def build_map():
    H, W = len(TOWN), len(TOWN[0])
    a = np.zeros((H * 16, W * 16), np.uint8)
    for y, row in enumerate(TOWN):
        for x, c in enumerate(row):
            a[y * 16:(y + 1) * 16, x * 16:(x + 1) * 16] = TILES[c]
    a[5 * 16:8 * 16, 11 * 16:14 * 16] = house()
    return a


# ------------------------------------------------------------------ sprites (ASCII: . clear, W L G K shades)
SH = {".": T, "W": 0, "L": 1, "G": 2, "K": 3}


def ascii_sprite(rows):
    assert all(len(r) == 16 for r in rows) and len(rows) == 16, rows
    return np.array([[SH[c] for c in r] for r in rows], np.uint8)


HEAD_FRONT = [
    "................",
    ".KK..........KK.",
    ".KLK........KLK.",
    ".KLLKKKKKKKKLLK.",
    ".KGGGKGGGGKGGGK.",
    "KGGGGGGGGGGGGGGK",
    "KGWKGGGGGGGGKWGK",
    "KGWKGGGGGGGGKWGK",
    "KGGGGGGKKGGGGGGK",
    ".KGGGGGGGGGGGGK.",
    "..KKKKKKKKKKKK..",
]
HEAD_BACK = [
    "................",
    ".KK..........KK.",
    ".KGK........KGK.",
    ".KGGKKKKKKKKGGK.",
    ".KGGGKGGGGKGGGK.",
    "KGGGGKGGGGKGGGGK",
    "KGGGGGKGGKGGGGGK",
    "KGGKGGGGGGGGKGGK",
    "KGGGKGGGGGGKGGGK",
    ".KGGGGGGGGGGGGK.",
    "..KKKKKKKKKKKK..",
]
BODY = {  # rows 11-15: hoodie + legs
    "stand": ["..KKKKKKKKKKKK..", ".KKKKKKWWKKKKKK.", ".KKKKKKWWKKKKKK.", "...KKK....KKK...", "...KKK....KKK..."],
    "stepL": ["..KKKKKKKKKKKK..", ".KKKKKKWWKKKKKK.", ".KKKKKKWWKKKKKK.", "...KKK....KKK...", "..........KKK..."],
    "stepR": ["..KKKKKKKKKKKK..", ".KKKKKKWWKKKKKK.", ".KKKKKKWWKKKKKK.", "...KKK....KKK...", "...KKK.........."],
}
BODY_BACK = {k: [r.replace("W", "K") for r in v] for k, v in BODY.items()}
SIDE = {  # facing left
    "stand": [
        "................",
        "...KK....KK.....",
        "...KLK..KLK.....",
        "...KLLKKLLK.....",
        "..KGGGGKGGGK....",
        ".KGGGGGGKGGGK...",
        ".KWKGGGGGKGGK...",
        "KKWKGGGGGGGGK...",
        ".KGGGGGGGGGGK.K.",
        "..KGGGGGGGGK..KK",
        "...KKKKKKKK...K.",
        "...KKKKKKKKK.KK.",
        "..KKWKKKKKKKKK..",
        "...KKKKKKKKK....",
        "....KKK.KKK.....",
        "....KKK.KKK.....",
    ],
}
SIDE["step"] = SIDE["stand"][:14] + ["...KKK...KKK....", "..KKK.....KKK..."]


def build_sprites():
    s = {}
    for name, body in BODY.items():
        s["d_" + name] = ascii_sprite(HEAD_FRONT + body)
        s["u_" + name] = ascii_sprite(HEAD_BACK + BODY_BACK[name])
    s["l_stand"], s["l_step"] = ascii_sprite(SIDE["stand"]), ascii_sprite(SIDE["step"])
    s["r_stand"], s["r_step"] = s["l_stand"][:, ::-1], s["l_step"][:, ::-1]
    bubble = ["................", "...KKKKKKKKKK...", "..KWWWWWWWWWWK..", "..KWWWWKKWWWWK..",
              "..KWWWWKKWWWWK..", "..KWWWWKKWWWWK..", "..KWWWWKKWWWWK..", "..KWWWWWWWWWWK..",
              "..KWWWWKKWWWWK..", "..KWWWWWWWWWWK..", "...KKKKKKKKKK...", "......KWK.......",
              ".......K........", "................", "................", "................"]
    s["bubble"] = ascii_sprite(bubble)
    g = TILES["w"].copy()                     # tall grass in front of the legs (lower 7 px)
    g[:9, :] = T
    s["grass"] = g
    s["mosslet"] = mosslet()
    return s


def mosslet():                                # the wild creature, 56 x 56
    im, d = shades(56, 56, T)
    d.ellipse((14, 48, 25, 55), 2, 3); d.ellipse((31, 48, 42, 55), 2, 3)          # feet
    d.ellipse((5, 16, 51, 53), 1, 3); d.ellipse((6, 17, 50, 52), 1, 3)          # body (2 px outline)
    d.ellipse((15, 32, 41, 51), 0)                                                # belly
    for x in (15, 33):                                                            # eyes
        d.ellipse((x, 24, x + 8, 35), 3)
        d.rectangle((x + 2, 26, x + 3, 28), 0)
    d.point((12, 37), 2); d.point((13, 38), 2); d.point((43, 37), 2); d.point((42, 38), 2)  # cheeks
    d.line((25, 39, 28, 41, 31, 39), 3)                                           # mouth
    d.line((28, 16, 28, 8), 3); d.line((29, 16, 29, 8), 3)                        # stem
    d.polygon(((28, 10), (18, 1), (11, 5), (20, 13)), 2, 3)                       # leaves
    d.polygon(((29, 10), (40, 0), (47, 5), (37, 13)), 2, 3)
    d.line((27, 10, 16, 4), 3); d.line((30, 10, 42, 3), 3)
    return np.asarray(im)


def cat_sprite(height_px=144):                # the silkscreen cat, straight at screen resolution
    cat = json.loads((HERE.parents[2] / "hardware" / "lib" / "cat.json").read_text())
    w = int(round(cat["aspect"] * height_px)) + 2
    ink, mask = Image.new("1", (w, height_px + 2), 1), Image.new("1", (w, height_px + 2), 0)
    di, dm = ImageDraw.Draw(ink), ImageDraw.Draw(mask)
    tr = lambda pts: [(w / 2 + x * height_px, (height_px + 2) / 2 + y * height_px) for x, y in pts]
    for p in cat["polys"]:
        di.polygon(tr(p["outline"]), fill=0)
        dm.polygon(tr(p["outline"]), fill=1)
        for h in p["holes"]:
            di.polygon(tr(h), fill=1)
    # fill the gaps inside the outline (hoodie, between shapes) so the cat is opaque
    m = np.asarray(mask, np.uint8)
    from collections import deque
    outside = np.zeros_like(m); q = deque()
    H, W = m.shape
    for x in range(W):
        for y in (0, H - 1):
            if not m[y, x]: q.append((y, x))
    for y in range(H):
        for x in (0, W - 1):
            if not m[y, x]: q.append((y, x))
    while q:
        y, x = q.popleft()
        if outside[y, x] or m[y, x]:
            continue
        outside[y, x] = 1
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < H and 0 <= nx < W and not outside[ny, nx] and not m[ny, nx]:
                q.append((ny, nx))
    return np.asarray(ink, np.uint8), (1 - outside).astype(np.uint8)


# ------------------------------------------------------------------ battle background (GB 268 x 168)
def battle_bg():
    im, d = shades(268, 168)
    d.ellipse((168, 60, 264, 80), 1, 2)                       # enemy's ground
    d.ellipse((8, 108, 120, 126), 1, 2)                       # ours
    d.line((14, 22, 14, 34), 3); d.line((14, 34, 140, 34), 3); d.line((140, 34, 136, 30), 3)   # enemy HP frame
    d.rectangle((38, 25, 138, 29), 0, 3)
    d.line((256, 86, 256, 114), 3); d.line((146, 114, 256, 114), 3); d.line((146, 114, 150, 110), 3)  # ours
    d.rectangle((158, 97, 254, 101), 0, 3)
    d.rectangle((0, 124, 267, 167), 0, 3); d.rectangle((2, 126, 265, 165), 0, 3)   # text box
    return np.asarray(im)


def main():
    sizes = {}
    a = build_map()
    ink, _ = to_screen(a)
    (OUT / "map.bin").write_bytes(panel_bytes(ink, pad_bits=8))
    sizes["map"] = [ink.shape[1], ink.shape[0], (ink.shape[0] + 8) // 8]
    preview("map", ink)

    bg, _ = to_screen(battle_bg())
    (OUT / "battle.bin").write_bytes(panel_bytes(bg))
    preview("battle", bg)

    for name, spr in build_sprites().items():
        ink, mask = to_screen(spr)
        (OUT / f"spr_{name}.bin").write_bytes(panel_bytes(mask) + panel_bytes(ink))
        sizes[name] = [ink.shape[1], ink.shape[0]]
        preview("spr_" + name, np.where(mask == 1, ink, 1), 4)
    ink, mask = cat_sprite()
    (OUT / "spr_cat.bin").write_bytes(panel_bytes(mask) + panel_bytes(ink))
    sizes["cat"] = [ink.shape[1], ink.shape[0]]
    preview("spr_cat", ink, 2)
    (OUT / "sprites.json").write_text(json.dumps(sizes))
    total = sum(f.stat().st_size for f in OUT.iterdir())
    print("assets: %d files, %d bytes" % (len(list(OUT.iterdir())), total))


main()
