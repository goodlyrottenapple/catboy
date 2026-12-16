"""
One-off: the back-silkscreen cat (a simplified Category Labs cat: tabby head,
hoodie, laptop, striped tail) drawn as vector shapes -> lib/cat.json, in the
same format as logo.json (polygons for a 1 mm-tall drawing, centred, y down, as
seen; silk.py scales and mirrors it for the back).

Silkscreen is one colour, so: head, ears, paw, feet, laptop and tail are solid
ink with the face, stripes and toes cut out; the (black) hoodie is just an
outline, the board showing through.  Everything nearer the viewer cuts a GAP
round itself out of what's behind, so overlapping shapes stay separate.  Sizes
are set for CAT_H mm: every line and gap >= ~0.3 mm (JLC silk minimum 0.15).

  uvx --with shapely --with pillow --with numpy python make_cat.py [preview.png]
"""
import json
import pathlib
import sys

from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import unary_union

HERE = pathlib.Path(__file__).resolve().parent
CAT_H = 19.0                     # mm, the size silk.py draws it at (layout of the strokes assumes this)
S = CAT_H / 900.0                # drawing units (reference-image pixels) -> mm
px = lambda mm: mm / S
GAP = px(0.32)                   # separation between overlapping shapes
LINE = px(0.36)                  # outline / whisker / mouth stroke
CUT = px(0.34)                   # stripe / toe cuts


def ell(cx, cy, rx, ry, rot=0):
    return affinity.rotate(affinity.scale(Point(cx, cy).buffer(1, 64), rx, ry), rot)


def bez(p0, p1, p2, n=24):        # quadratic Bezier points
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def stroke(pts, w=LINE):
    return LineString(pts).buffer(w / 2, cap_style="round", join_style="round")


def rounded(poly, r):
    return poly.buffer(-r, join_style="round").buffer(r, join_style="round")


def wedge(p0, p1, w0, w1):        # tapered stroke p0 (width w0) -> p1 (width w1)
    return unary_union([Point(p0).buffer(w0 / 2), Point(p1).buffer(w1 / 2)]).convex_hull


# ---- tail (back) --------------------------------------------------------------
tail_path = [(770, 815), (815, 775), (845, 700), (840, 610), (850, 540), (880, 480), (905, 455)]
tail = stroke(tail_path, 92)
for (x0, y0), (x1, y1) in ((( 790, 760), (870, 790)), ((800, 680), (880, 690)),
                           ((800, 600), (885, 600)), ((815, 525), (895, 540))):
    tail = tail.difference(stroke([(x0, y0), (x1, y1)], CUT))

# ---- hoodie: outline only -------------------------------------------------------
body_out = Polygon(bez((390, 470), (300, 500), (285, 600))[:-1] + bez((285, 600), (265, 720), (280, 815))
                   + [(780, 815)] + bez((780, 815), (790, 700), (770, 600))[1:]
                   + bez((770, 600), (745, 495), (650, 470))[1:])
hoodie = body_out.difference(body_out.buffer(-LINE))
hoodie = hoodie.union(stroke([(470, 505), (470, 615)]))                         # zip
sleeve = stroke(bez((770, 640), (700, 735), (600, 745)))                          # arm towards the paw
c_ring = Point(740, 600).buffer(px(0.75)).difference(Point(740, 600).buffer(px(0.75) - LINE))
c_ring = c_ring.difference(Polygon([(740, 600), (800, 560), (800, 640)]))       # the "C" on the sleeve
hoodie = unary_union([hoodie, sleeve, c_ring])

# ---- feet ----------------------------------------------------------------------
feet = unary_union([ell(300, 885, 105, 68), ell(565, 885, 195, 72)])
feet = rounded(feet, 6)
feet = feet.difference(stroke([(437, 875), (437, 960)], GAP))                     # between the feet
for x in (250, 300, 360, 470, 520):                                             # toes
    feet = feet.difference(stroke([(x, 905), (x, 975)], CUT))

# ---- head ------------------------------------------------------------------------
head = ell(518, 315, 250, 182)
ears = [rounded(Polygon([(268, 250), (300, 62), (430, 150)]), 22),
        rounded(Polygon([(605, 140), (762, 70), (772, 255)]), 22)]
head = unary_union([head] + ears)
inner_ears = [rounded(Polygon([(310, 200), (318, 112), (385, 160)]), 8),
              rounded(Polygon([(650, 155), (735, 115), (735, 210)]), 8)]
eyes = [ell(362, 320, 27, 40), ell(533, 307, 27, 40)]
brows = [stroke(bez((328, 245), (360, 222), (395, 240))), stroke(bez((500, 238), (535, 218), (570, 240)))]
nose = rounded(Polygon([(400, 352), (482, 352), (441, 397)]), 10)
mouth = [stroke([(441, 390), (441, 405)]),
         stroke(bez((372, 385), (395, 438), (441, 405))), stroke(bez((441, 405), (487, 438), (510, 385)))]
stripes = [wedge((470, 112), (440, 175), 34, 18), wedge((535, 110), (510, 168), 34, 18),
           wedge((600, 122), (565, 160), 30, 16),                                   # forehead
           wedge((775, 285), (650, 325), 34, 14), wedge((775, 340), (660, 372), 34, 14),
           wedge((770, 395), (680, 410), 30, 14),                                   # right cheek
           wedge((262, 305), (305, 325), 30, 14)]                                   # left cheek
whiskers = [stroke([(185, 318), (300, 342)]), stroke([(188, 398), (300, 376)]),
            stroke([(730, 342), (850, 318)]), stroke([(730, 380), (845, 400)])]
outline = head
head = head.difference(unary_union(inner_ears + eyes + brows + [nose] + mouth + stripes))
# whiskers: ink sticking out of the cheeks (just the part outside the head)
head = unary_union([head, unary_union(whiskers).difference(outline.buffer(GAP))])

# ---- laptop ----------------------------------------------------------------------
screen = rounded(Polygon([(100, 612), (380, 642), (450, 868), (160, 832)]), 18)
screen = screen.difference(Point(268, 742).buffer(px(0.55)))                    # its logo
base = rounded(Polygon([(440, 836), (610, 800), (618, 828), (452, 872)]), 6)
laptop = unary_union([screen, base])

# ---- paw (on the keyboard) ---------------------------------------------------------
paw = rounded(unary_union([ell(530, 755, 80, 48)]), 4)
for x in (500, 545):
    paw = paw.difference(stroke([(x, 770), (x, 800)], CUT))

# ---- compose, back to front -----------------------------------------------------------
ink = Polygon()
for layer in (tail, hoodie, feet, head, laptop, paw):
    ink = ink.difference(layer.buffer(GAP)).union(layer)
ink = ink.buffer(px(0.02)).buffer(-px(0.02))            # tidy slivers
ink = MultiPolygon([p for p in getattr(ink, "geoms", [ink]) if p.area * S * S > 0.08])
ink = ink.simplify(0.6)

x0, y0, x1, y1 = ink.bounds
s, cx, cy = 1.0 / (y1 - y0), (x0 + x1) / 2, (y0 + y1) / 2
norm = lambda pts: [[round((x - cx) * s, 5), round((y - cy) * s, 5)] for x, y in pts]
out = [{"outline": norm(p.exterior.coords), "holes": [norm(h.coords) for h in p.interiors]} for p in ink.geoms]
(HERE / "lib" / "cat.json").write_text(json.dumps({"aspect": (x1 - x0) / (y1 - y0), "height_mm": CAT_H, "polys": out}))
print(f"cat: {len(out)} polygons, {(x1 - x0) * S:.1f} x {(y1 - y0) * S:.1f} mm")

if len(sys.argv) > 1:              # preview: white ink on the board's colour, at 40 px/mm
    from PIL import Image, ImageDraw
    k = 40 * S
    W, H = int((x1 - x0) * k) + 40, int((y1 - y0) * k) + 40
    im = Image.new("RGB", (W, H), (20, 60, 35)); d = ImageDraw.Draw(im)
    tr = lambda pts: [((x - x0) * k + 20, (y - y0) * k + 20) for x, y in pts]
    for p in ink.geoms:
        d.polygon(tr(p.exterior.coords), fill=(240, 240, 235))
        for h in p.interiors:
            d.polygon(tr(h.coords), fill=(20, 60, 35))
    im.save(sys.argv[1])
