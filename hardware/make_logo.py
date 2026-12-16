"""
One-off: trace lib/category-labs.png (the Category Labs GitHub avatar, a serif
"C" with a dot) into silkscreen polygons -> lib/logo.json.  Everything that
isn't the light background is ink (silkscreen is one colour).  Coordinates are
mm for a 1 mm-tall logo, centred, y down, as seen (silk.py mirrors it for the
back).

  uvx --with scikit-image --with shapely --with pillow --with numpy python make_logo.py
"""
import json
import pathlib

import numpy as np
from PIL import Image
from shapely.geometry import Polygon
from skimage import measure

HERE = pathlib.Path(__file__).resolve().parent
im = Image.open(HERE / "lib" / "category-labs.png").convert("RGB")
im = im.resize((im.width * 4, im.height * 4), Image.LANCZOS)          # smoother outlines
a = np.asarray(im).astype(float)
ink = (a.min(axis=2) < 150).astype(float)                              # black C + orange dot
ink = np.pad(ink, 2)
shapes = []
for c in measure.find_contours(ink, 0.5):
    p = Polygon([(x, y) for y, x in c]).buffer(0)
    if p.area > 50:
        shapes.append(p.simplify(1.0))
# even-odd: a contour inside another is a hole
shapes.sort(key=lambda p: -p.area)
polys = []
for p in shapes:
    for i, q in enumerate(polys):
        if q.contains(p):
            polys[i] = q.difference(p); break
    else:
        polys.append(p)
x0, y0, x1, y1 = (min(p.bounds[0] for p in polys), min(p.bounds[1] for p in polys),
                  max(p.bounds[2] for p in polys), max(p.bounds[3] for p in polys))
s, cx, cy = 1.0 / (y1 - y0), (x0 + x1) / 2, (y0 + y1) / 2
norm = lambda pts: [[round((x - cx) * s, 5), round((y - cy) * s, 5)] for x, y in pts]
out = [{"outline": norm(p.exterior.coords), "holes": [norm(h.coords) for h in p.interiors]} for p in polys]
(HERE / "lib" / "logo.json").write_text(json.dumps({"aspect": (x1 - x0) / (y1 - y0), "polys": out}))
print(len(out), "polygons, aspect", round((x1 - x0) / (y1 - y0), 3), "points", sum(len(p["outline"]) for p in out))
