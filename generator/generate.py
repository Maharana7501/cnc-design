#!/usr/bin/env python3
"""Daily CNC 2D design generator.

Makes new jaali / mandala / border / corner designs every run and writes, per design:
  .dxf (mm, closed polylines, layers OUTLINE + JAALI_CUT)
  .svg (mm, stroke-only paths for CAM import)
  .ai  (PDF-based Illustrator file, opens in Adobe Illustrator / CorelDRAW)
  .png (preview for the website)
and appends everything to designs/manifest.json.

Every hole is "opened" with the cutter radius, so whatever is drawn can actually be
cut with the chosen end mill (default 6 mm) and every web is at least WEB mm wide.

Usage:
  python generator/generate.py                 # today's date, 4 designs
  python generator/generate.py --date 2026-12-14 --count 6 --tool 6 --web 6
"""
import argparse, datetime as dt, json, math, os, random

import ezdxf
from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas as pdfcanvas
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union, voronoi_diagram
from shapely.geometry import MultiPoint

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "designs")
MM2PT = 72 / 25.4


# ---------------------------------------------------------------- lattice pieces
def circle(x, y, r, n=96):
    return Point(x, y).buffer(r, quad_segs=n // 4).exterior


def poly_ring(pts):
    return LineString(list(pts) + [pts[0]])


def rot_square(x, y, s, a=45):
    sq = box(x - s / 2, y - s / 2, x + s / 2, y + s / 2)
    return affinity.rotate(sq, a, origin=(x, y)).exterior


def star(x, y, ro, ri, n, rot=0):
    pts = []
    for k in range(2 * n):
        r = ro if k % 2 == 0 else ri
        a = math.pi * k / n + rot
        pts.append((x + r * math.cos(a), y + r * math.sin(a)))
    return poly_ring(pts)


def grid_points(bounds, c, hexa=False):
    minx, miny, maxx, maxy = bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    nxh = int((maxx - minx) / c / 2) + 2
    rows = int((maxy - miny) / (c * (0.866 if hexa else 1)) / 2) + 2
    for j in range(-rows, rows + 1):
        yy = cy + j * c * (0.866 if hexa else 1)
        off = (c / 2 if (hexa and j % 2) else 0)
        for i in range(-nxh, nxh + 1):
            yield cx + i * c + off, yy


LATTICES = {}


def lattice(name):
    def deco(fn):
        LATTICES[name] = fn
        return fn
    return deco


@lattice("Flower of Life")
def lat_flower(b, c, R):
    k = R.uniform(0.5, 0.62)
    return [circle(x, y, c * k) for x, y in grid_points(b, c, hexa=True)]


@lattice("Overlapping Circles")
def lat_circles(b, c, R):
    k = R.uniform(0.62, 0.74)
    pts = list(grid_points(b, c))
    out = [circle(x, y, c * k) for x, y in pts]
    if R.random() < 0.6:
        out += [circle(x, y, c * R.uniform(0.16, 0.24)) for x, y in pts]
    return out


@lattice("Eight Point Star")
def lat_star8(b, c, R):
    s = c * R.uniform(0.62, 0.74)
    out = []
    for x, y in grid_points(b, c):
        out += [rot_square(x, y, s, 0), rot_square(x, y, s, 45)]
    if R.random() < 0.5:
        out += [circle(x + c / 2, y + c / 2, c * 0.18) for x, y in grid_points(b, c)]
    return out


@lattice("Diamond Trellis")
def lat_trellis(b, c, R):
    minx, miny, maxx, maxy = b
    L = max(maxx - minx, maxy - miny) * 2
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    out = []
    n = int(L / c) + 2
    for i in range(-n, n + 1):
        o = i * c
        out.append(LineString([(cx + o - L, cy - L), (cx + o + L, cy + L)]))
        out.append(LineString([(cx + o - L, cy + L), (cx + o + L, cy - L)]))
    rr = R.uniform(0.18, 0.28)
    out += [circle(x, y, c * rr) for x, y in grid_points(b, c)]
    if R.random() < 0.5:
        out += [circle(x + c / 2, y, c * rr * 0.7) for x, y in grid_points(b, c)]
    return out


@lattice("Hex Rosette")
def lat_hex(b, c, R):
    out = []
    n = R.choice([6, 12])
    for x, y in grid_points(b, c, hexa=True):
        out.append(star(x, y, c * 0.48, c * R.uniform(0.28, 0.36), n // 2 if n == 12 else 6, math.pi / 6))
        out.append(circle(x, y, c * 0.16))
    return out


@lattice("Ogee Waves")
def lat_ogee(b, c, R):
    minx, miny, maxx, maxy = b
    amp = c * R.uniform(0.22, 0.32)
    out = []
    y = miny - c
    while y < maxy + c:
        for ph in (0, math.pi):
            pts = [(x, y + amp * math.sin(2 * math.pi * (x - minx) / c + ph))
                   for x in [minx - c + k * c / 24 for k in range(int((maxx - minx + 2 * c) / (c / 24)) + 1)]]
            out.append(LineString(pts))
        y += c * 0.75
    return out


@lattice("Interlaced Rings")
def lat_rings(b, c, R):
    k1, k2 = R.uniform(0.42, 0.5), R.uniform(0.25, 0.32)
    out = []
    for x, y in grid_points(b, c, hexa=True):
        out += [circle(x, y, c * k1), circle(x, y, c * k2)]
    return out


@lattice("Petal Grid")
def lat_petal(b, c, R):
    k = R.uniform(0.5, 0.58)
    out = []
    for x, y in grid_points(b, c):
        out += [circle(x + c / 2, y, c * k), circle(x, y + c / 2, c * k)]
    if R.random() < 0.5:
        out += [circle(x, y, c * 0.14) for x, y in grid_points(b, c)]
    return out


@lattice("Star and Cross")
def lat_starcross(b, c, R):
    out = []
    for x, y in grid_points(b, c):
        out.append(star(x, y, c * 0.5, c * R.uniform(0.24, 0.3), 8, math.pi / 8))
        if R.random() < 0.5:
            out.append(rot_square(x + c / 2, y + c / 2, c * 0.3, 45))
    return out


@lattice("Moroccan Lantern")
def lat_lantern(b, c, R):
    k = R.uniform(0.5, 0.56)
    out = []
    for x, y in grid_points(b, c):
        out += [circle(x + c / 2, y, c * k), circle(x - c / 2, y, c * k)]
    return out


@lattice("Square Lattice")
def lat_square(b, c, R):
    out = [rot_square(x, y, c * R.uniform(0.55, 0.7), R.choice([0, 45])) for x, y in grid_points(b, c)]
    out += [circle(x + c / 2, y + c / 2, c * R.uniform(0.15, 0.22)) for x, y in grid_points(b, c)]
    return out


# ---------------------------------------------------------------- design kinds
def make_holes(panel, inner, lines, web, tool):
    """Material = lattice lines buffered to web width + frame. Holes = the rest, opened with the tool radius."""
    mat = unary_union([g.buffer(web / 2, quad_segs=8) for g in lines]).intersection(inner.buffer(web))
    region = inner.difference(mat)
    tr = tool / 2
    holes = []
    for g in getattr(region, "geoms", [region]):
        if g.is_empty or g.geom_type != "Polygon":
            continue
        cut = g.buffer(-tr, quad_segs=8).buffer(tr, quad_segs=8)  # only what a tool of this size reaches
        for p in getattr(cut, "geoms", [cut]):
            if p.geom_type == "Polygon" and p.area > (tool * tool * 1.2):
                holes.append(Polygon(p.exterior).simplify(0.08))
    return holes


def design_panel(R, tool, web):
    W, H = R.choice([(450, 450), (600, 600), (450, 900), (600, 1200), (300, 600), (400, 800), (500, 1000), (300, 300), (600, 900)])
    frame = R.choice([30, 40, 50])
    names = list(LATTICES)
    name = R.choice(names)
    c = R.choice([55, 60, 70, 75, 85, 90, 100, 110]) * (1 if min(W, H) >= 450 else 0.8)
    shape = R.choice(["Rect"] * 3 + (["Arch", "Octagon"] if H >= W else []))
    if shape == "Arch":
        panel = unary_union([box(0, 0, W, H - W / 2), Point(W / 2, H - W / 2).buffer(W / 2, quad_segs=48)])
    elif shape == "Octagon":
        k = W * 0.29
        panel = Polygon([(k, 0), (W - k, 0), (W, k), (W, H - k), (W - k, H), (k, H), (0, H - k), (0, k)])
    else:
        panel = box(0, 0, W, H)
    inner = panel.buffer(-frame, join_style=2 if shape != "Arch" else 1)
    lines = LATTICES[name](inner.bounds, c, R)
    style = name
    if R.random() < 0.3:
        n2 = R.choice([n for n in names if n != name])
        lines += LATTICES[n2](inner.bounds, c * R.choice([1, 2]), R)
        style = f"{name} + {n2}"
    holes = make_holes(panel, inner, lines, web, tool)
    label = {"Rect": "Jaali Panel", "Arch": "Arch Door Jaali", "Octagon": "Octagon Jaali"}[shape]
    return dict(kind=label if shape != "Rect" else "Jaali panel", style=style, w=W, h=H, outline=[panel], holes=holes,
                title=f"{label} · {style} · {W}×{H} mm")


def design_round(R, tool, web):
    D = R.choice([300, 400, 450, 600])
    r0 = D / 2
    rim = R.choice([22, 28, 35])
    n = R.choice([8, 10, 12] if D < 400 else [8, 10, 12, 16])
    cx = cy = r0
    disk = Point(cx, cy).buffer(r0, quad_segs=64)
    inner = Point(cx, cy).buffer(r0 - rim, quad_segs=64)
    lines = []
    rings = 3 if D < 400 else R.randint(3, 4)
    ri = r0 - rim
    for k in range(1, rings + 1):
        rr = ri * k / (rings + 0.6)
        lines.append(circle(cx, cy, rr, 160))
        m = n * (1 if k < 3 else 2)
        pr = ri / (rings + 0.6) * R.uniform(0.45, 0.62)
        for j in range(m):
            a = 2 * math.pi * (j + (0.5 if k % 2 else 0)) / m
            lines.append(circle(cx + rr * math.cos(a), cy + rr * math.sin(a), pr))
    for j in range(n):
        a = 2 * math.pi * j / n
        lines.append(LineString([(cx, cy), (cx + r0 * math.cos(a), cy + r0 * math.sin(a))]))
    lines.append(star(cx, cy, ri * 0.22, ri * 0.12, n, 0))
    holes = make_holes(disk, inner, lines, web, tool)
    return dict(kind="Round mandala jaali", style=f"{n}-fold mandala", w=D, h=D, outline=[disk], holes=holes,
                title=f"Mandala Jaali · {n}-fold · Ø{D} mm")


def design_border(R, tool, web):
    L, Hh = R.choice([(1200, 120), (1000, 150), (900, 100), (1200, 180)])
    edge = R.choice([18, 22, 25])
    panel = box(0, 0, L, Hh)
    inner = box(edge, edge, L - edge, Hh - edge)
    ih = Hh - 2 * edge
    cy = Hh / 2
    step = ih * R.uniform(0.9, 1.3)
    lines = []
    style = R.choice(["Chain of circles", "Lotus repeat", "Diamond chain", "Wave vine"])
    x = edge - step
    while x < L + step:
        if style == "Chain of circles":
            lines += [circle(x, cy, ih * 0.55), circle(x + step / 2, cy, ih * 0.22)]
        elif style == "Lotus repeat":
            lines += [circle(x, cy - ih * 0.45, ih * 0.6), circle(x, cy + ih * 0.45, ih * 0.6), circle(x + step / 2, cy, ih * 0.18)]
        elif style == "Diamond chain":
            lines += [rot_square(x, cy, ih * 0.78), circle(x, cy, ih * 0.16)]
        else:
            lines.append(circle(x, cy, ih * 0.2))
        x += step
    if style == "Wave vine":
        for ph in (0, math.pi):
            lines.append(LineString([(xx, cy + ih * 0.33 * math.sin(2 * math.pi * xx / step + ph)) for xx in [k * 2.0 for k in range(int(L / 2) + 1)]]))
    holes = make_holes(panel, inner, lines, web, tool)
    return dict(kind="Border strip", style=style, w=L, h=Hh, outline=[panel], holes=holes,
                title=f"Border Jaali · {style} · {L}×{Hh} mm")


def design_corner(R, tool, web):
    S = R.choice([250, 300, 350, 400])
    arm = S * R.uniform(0.3, 0.4)
    fr = R.choice([18, 22])
    # bracket: square with a quarter-circle bite at the far corner
    shape = box(0, 0, S, S).difference(Point(S, S).buffer(S - arm, quad_segs=48))
    inner = shape.buffer(-fr, join_style=2)
    lines = []
    n_arcs = R.randint(3, 4) if S < 320 else R.randint(3, 5)
    for k in range(1, n_arcs + 1):
        lines.append(circle(0, 0, S * k / (n_arcs + 0.5), 200))
    spokes = R.choice([4, 5, 6]) if S < 320 else R.choice([5, 6, 7, 9])
    for j in range(spokes + 1):
        a = (math.pi / 2) * j / spokes
        lines.append(LineString([(0, 0), (S * 1.5 * math.cos(a), S * 1.5 * math.sin(a))]))
    rr = S / (n_arcs + 0.5)
    for k in range(1, n_arcs + 1):
        for j in range(spokes):
            a = (math.pi / 2) * (j + 0.5) / spokes
            lines.append(circle(rr * (k - 0.5) * math.cos(a), rr * (k - 0.5) * math.sin(a), rr * 0.22))
    holes = make_holes(shape, inner, lines, web, tool)
    outline = [shape] if shape.geom_type == "Polygon" else list(shape.geoms)
    return dict(kind="Corner bracket", style=f"{spokes}-spoke fan", w=S, h=S, outline=outline, holes=holes,
                title=f"Corner Bracket Jaali · Fan · {S}×{S} mm")


# ---------------------------------------------------------------- market styles (popular in Indian CNC / MDF jaali work)
MARKET = {}


def market(name):
    def deco(fn):
        MARKET[name] = fn
        return fn
    return deco


@market("Moroccan Quatrefoil")
def m_quatrefoil(b, c, R):
    r, o = c * R.uniform(0.2, 0.24), c * R.uniform(0.17, 0.2)
    out = []
    for x, y in grid_points(b, c):
        q = unary_union([Point(x + dx, y + dy).buffer(r, quad_segs=16) for dx, dy in ((o, 0), (-o, 0), (0, o), (0, -o))])
        out.append(q.exterior)
    return out


@market("Honeycomb")
def m_honey(b, c, R):
    rr = c / math.sqrt(3)
    return [poly_ring([(x + rr * math.cos(math.pi / 6 + k * math.pi / 3), y + rr * math.sin(math.pi / 6 + k * math.pi / 3)) for k in range(6)])
            for x, y in grid_points(b, c, hexa=True)]


@market("Modern Voronoi")
def m_voronoi(b, c, R):
    minx, miny, maxx, maxy = b
    pts = [(x + R.uniform(-0.35, 0.35) * c, y + R.uniform(-0.35, 0.35) * c) for x, y in grid_points(b, c)]
    cells = voronoi_diagram(MultiPoint(pts), envelope=box(minx - c, miny - c, maxx + c, maxy + c))
    return [g.exterior for g in cells.geoms]


@market("Parametric Waves")
def m_waves(b, c, R):
    minx, miny, maxx, maxy = b
    gap, amp, per = c * R.uniform(0.28, 0.4), c * R.uniform(0.25, 0.6), (maxx - minx) / R.choice([1, 1.5, 2])
    out, y = [], miny - amp
    while y < maxy + amp:
        pts = [(x, y + amp * math.sin(2 * math.pi * (x - minx) / per) * math.sin(math.pi * (x - minx) / (maxx - minx)))
               for x in [minx - 5 + k * 3 for k in range(int((maxx - minx + 10) / 3) + 1)]]
        out.append(LineString(pts))
        y += gap
    return out


@market("Leaf Vine")
def m_leaf(b, c, R):
    minx, miny, maxx, maxy = b
    out, x = [], minx + c / 2
    L, Wd = c * R.uniform(0.38, 0.48), c * R.uniform(0.16, 0.2)
    while x < maxx:
        stem = [(x + c * 0.12 * math.sin(2 * math.pi * (y - miny) / c), y) for y in [miny - 5 + k * 3 for k in range(int((maxy - miny + 10) / 3) + 1)]]
        out.append(LineString(stem))
        y, side = miny + c / 2, 1
        while y < maxy:
            sx = x + c * 0.12 * math.sin(2 * math.pi * (y - miny) / c)
            leaf = Point(0, 0).buffer(1, quad_segs=16)
            leaf = affinity.scale(leaf, L / 2, Wd / 2)
            leaf = affinity.rotate(leaf, 35 * side, origin=(0, 0))
            leaf = affinity.translate(leaf, sx + side * L * 0.45, y)
            out.append(leaf.exterior)
            y += c * 0.45
            side *= -1
        x += c
    return out


@market("Sunburst")
def m_sun(b, c, R):
    minx, miny, maxx, maxy = b
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    Rm = math.hypot(maxx - minx, maxy - miny)
    n = R.choice([24, 32, 36, 48])
    out = [LineString([(cx, cy), (cx + Rm * math.cos(2 * math.pi * k / n), cy + Rm * math.sin(2 * math.pi * k / n))]) for k in range(n)]
    out += [circle(cx, cy, r, 200) for r in [c * (0.6 + 0.9 * k) for k in range(int(Rm / (c * 0.9)) + 1)]]
    return out


@market("Mughal Star")
def m_mughal(b, c, R):
    out = []
    for x, y in grid_points(b, c):
        out.append(star(x, y, c * 0.5, c * 0.36, 8, math.pi / 8))
        out.append(star(x, y, c * 0.26, c * 0.16, 8, 0))
        out.append(rot_square(x + c / 2, y + c / 2, c * 0.22, 45))
    return out


@market("Kashmiri Lattice")
def m_kashmiri(b, c, R):
    out = []
    for x, y in grid_points(b, c):
        out.append(poly_ring([(x + c * 0.54 * math.cos(math.pi / 8 + k * math.pi / 4), y + c * 0.54 * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]))
        if R.random() < 0.7:
            out.append(rot_square(x, y, c * 0.34, 45))
    return out


@market("Triangle Geometric")
def m_tri(b, c, R):
    minx, miny, maxx, maxy = b
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    L = math.hypot(maxx - minx, maxy - miny)
    out = []
    for ang in (0, 60, 120):
        a = math.radians(ang)
        n = int(L / (c * 0.866)) + 2
        for k in range(-n, n + 1):
            ox, oy = -math.sin(a) * k * c * 0.866, math.cos(a) * k * c * 0.866
            out.append(LineString([(cx + ox - L * math.cos(a), cy + oy - L * math.sin(a)), (cx + ox + L * math.cos(a), cy + oy + L * math.sin(a))]))
    if R.random() < 0.6:
        out += [circle(x, y, c * 0.14) for x, y in grid_points(b, c, hexa=True)]
    return out


@market("Star Hexagon")
def m_starhex(b, c, R):
    out = []
    for x, y in grid_points(b, c, hexa=True):
        out.append(star(x, y, c * 0.5, c * 0.29, 6, math.pi / 6))
        out.append(poly_ring([(x + c * 0.17 * math.cos(k * math.pi / 3), y + c * 0.17 * math.sin(k * math.pi / 3)) for k in range(6)]))
    return out


@market("Paisley Buti")
def m_paisley(b, c, R):
    out, m = [], R.choice([2, 3])
    for j, (x, y) in enumerate(grid_points(b, c, hexa=True)):
        pts = [(math.cos(t), math.sin(t) * abs(math.sin(t / 2)) ** m) for t in [k * 2 * math.pi / 80 for k in range(80)]]
        g = affinity.scale(Polygon(pts), c * 0.42, c * 0.42)
        g = affinity.rotate(g, (j % 4) * 90 + 45, origin=(0, 0))
        out.append(affinity.translate(g, x, y).exterior)
        out.append(circle(x - c * 0.08, y, c * 0.1))
    return out


@market("Lotus Flower Grid")
def m_lotus(b, c, R):
    out, n = [], R.choice([5, 6, 8])
    for x, y in grid_points(b, c, hexa=R.random() < 0.5):
        for k in range(n):
            e = affinity.scale(Point(0, 0).buffer(1, quad_segs=12), c * 0.2, c * 0.08)
            e = affinity.translate(e, c * 0.2, 0)
            out.append(affinity.translate(affinity.rotate(e, 360 * k / n, origin=(0, 0)), x, y).exterior)
        out.append(circle(x, y, c * 0.07))
    return out


def design_market(R, tool, web):
    W, H = R.choice([(450, 900), (600, 1200), (300, 900), (600, 600), (450, 450), (400, 1200), (900, 2100), (600, 1800)])
    frame = R.choice([30, 40, 50])
    name = R.choice(list(MARKET))
    c = R.choice([60, 70, 80, 90, 100, 120]) * min(2.0, max(0.8, min(W, H) / 450))
    shape = R.choice(["Rect", "Rect", "Pointed Arch", "Round Arch"]) if H > W else "Rect"
    if shape == "Pointed Arch":
        base = H - W * 0.85
        arch = Point(0, base).buffer(W, quad_segs=64).intersection(Point(W, base).buffer(W, quad_segs=64)).intersection(box(0, base, W, H))
        panel = unary_union([box(0, 0, W, base), arch])
    elif shape == "Round Arch":
        panel = unary_union([box(0, 0, W, H - W / 2), Point(W / 2, H - W / 2).buffer(W / 2, quad_segs=48)])
    else:
        panel = box(0, 0, W, H)
    inner = panel.buffer(-frame, join_style=2 if shape == "Rect" else 1)
    lines = MARKET[name](inner.bounds, c, R)
    web = max(web, round(min(W, H) / 60))  # big partitions need thicker bridges
    holes = make_holes(panel, inner, lines, web, tool)
    label = {"Rect": "Partition Jaali", "Pointed Arch": "Mandir Arch Jaali", "Round Arch": "Arch Door Jaali"}[shape]
    return dict(kind=label, style=name, w=W, h=H, outline=[panel], holes=holes, title=f"{label} · {name} · {W}×{H} mm")


KINDS = [design_panel, design_round, design_border, design_corner, design_market]


# ---------------------------------------------------------------- writers
def rings_of(d):
    rnd = lambda pts: [(round(x, 2), round(y, 2)) for x, y in pts]
    for p in d["outline"]:
        yield "OUTLINE", rnd(p.exterior.coords)
    for p in d["holes"]:
        yield "JAALI_CUT", rnd(p.exterior.coords)


def flipy(pts, H):
    return [(x, H - y) for x, y in pts]


def write_dxf(d, path):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4  # mm
    doc.layers.add("OUTLINE", color=1)
    doc.layers.add("JAALI_CUT", color=5)
    msp = doc.modelspace()
    for layer, pts in rings_of(d):
        msp.add_lwpolyline(pts[:-1], close=True, dxfattribs={"layer": layer})
    doc.saveas(path)


def write_svg(d, path):
    W, H = d["w"], d["h"]
    parts = []
    for layer, pts in rings_of(d):
        p = flipy(pts, H)
        dstr = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in p[:-1]) + " Z"
        col = "#d40000" if layer == "OUTLINE" else "#0050d4"
        parts.append(f'<path class="{layer}" d="{dstr}" fill="none" stroke="{col}" stroke-width="0.3"/>')
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">\n'
           f'<title>{d["title"]}</title>\n' + "\n".join(parts) + "\n</svg>\n")
    open(path, "w").write(svg)


def write_ai(d, path):
    W, H = d["w"] * MM2PT, d["h"] * MM2PT
    c = pdfcanvas.Canvas(path, pagesize=(W, H), pageCompression=1)
    c.setTitle(d["title"])
    c.setCreator("CNC Daily Designs")
    c.setLineWidth(0.5)
    for layer, pts in rings_of(d):
        c.setStrokeColorRGB(*((0.83, 0, 0) if layer == "OUTLINE" else (0, 0.31, 0.83)))
        p = c.beginPath()
        p.moveTo(pts[0][0] * MM2PT, pts[0][1] * MM2PT)
        for x, y in pts[1:]:
            p.lineTo(x * MM2PT, y * MM2PT)
        p.close()
        c.drawPath(p, stroke=1, fill=0)
    c.showPage()
    c.save()


def write_png(d, path, size=900):
    W, H = d["w"], d["h"]
    s = (size - 40) / max(W, H)
    iw, ih = int(W * s) + 40, int(H * s) + 40
    im = Image.new("RGB", (iw, ih), (24, 25, 27))
    dr = ImageDraw.Draw(im)
    tf = lambda pts: [(20 + x * s, 20 + (H - y) * s) for x, y in pts]
    for p in d["outline"]:
        dr.polygon(tf(p.exterior.coords), fill=(200, 155, 98))
    for p in d["holes"]:
        dr.polygon(tf(p.exterior.coords), fill=(24, 25, 27))
    im.save(path, optimize=True)


def slugify(t):
    keep = "".join(ch.lower() if ch.isalnum() else "-" for ch in t)
    while "--" in keep:
        keep = keep.replace("--", "-")
    return keep.strip("-")[:60]


# ---------------------------------------------------------------- library (big one-time batch)
def lib_one(args):
    """Build one library design from its number. Files: <n>.zip (DXF+SVG+AI) and <n>.png."""
    import tempfile, zipfile
    n, out, tool, web = args
    R = random.Random(f"library-{n}")
    fn = (R.choices([design_market, design_panel], weights=[85, 15])[0] if n >= 12000
          else R.choices([design_market, design_panel, design_round, design_border, design_corner], weights=[60, 22, 10, 4, 4])[0] if n >= 9000
          else design_market if n >= 5000 else R.choices(KINDS[:4], weights=[50, 25, 12, 13])[0])
    for _ in range(8):
        d = fn(R, tool, web)
        if len(d["holes"]) >= (12 if fn is design_market else 6) and sum(h.area for h in d["holes"]) > 0.25 * sum(o.area for o in d["outline"]) and max(h.area for h in d["holes"]) < 0.08 * sum(o.area for o in d["outline"]):
            break
    slug = f"{n:04d}-{slugify(d['kind'] + '-' + d['style'])}"
    sub = os.path.join(out, "library", f"{(n - 1) // 250 + 1:02d}")
    os.makedirs(sub, exist_ok=True)
    base = os.path.join(sub, slug)
    with tempfile.TemporaryDirectory() as td:
        t = os.path.join(td, slug)
        write_dxf(d, t + ".dxf"); write_svg(d, t + ".svg"); write_ai(d, t + ".ai")
        with zipfile.ZipFile(base + ".zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for ext in ("dxf", "svg", "ai"):
                z.write(f"{t}.{ext}", f"{slug}.{ext}")
    write_png(d, base + ".png", size=480)
    rel = os.path.relpath(base, os.path.dirname(out)).replace(os.sep, "/")
    return dict(id=f"lib-{n:04d}", no=n, title=f"#{n:04d} {d['title']}", kind=d["kind"], style=d["style"],
                width_mm=d["w"], height_mm=d["h"], holes=len(d["holes"]), tool_mm=tool, web_mm=web,
                key=f"{d['kind']}|{d['style']}|{d['w']}|{d['h']}|{len(d['holes'])}",
                files={"zip": rel + ".zip", "png": rel + ".png"})


def build_library(count, start, out, tool, web):
    from multiprocessing import Pool
    path = os.path.join(out, "library.json")
    lib = json.load(open(path)) if os.path.exists(path) else []
    have = {x["no"] for x in lib}
    todo = [(n, out, tool, web) for n in range(start, start + count) if n not in have]
    with Pool() as pool:
        for i, item in enumerate(pool.imap_unordered(lib_one, todo, chunksize=4), 1):
            lib.append(item)
            if i % 100 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    seen, clean = set(), []
    for x in sorted(lib, key=lambda x: x["no"]):
        if x["key"] in seen:  # drop exact repeats
            for f in x["files"].values():
                try: os.remove(os.path.join(os.path.dirname(out), f))
                except OSError: pass
            continue
        seen.add(x["key"]); clean.append(x)
    json.dump(clean, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
    print(f"library: {len(clean)} designs")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--tool", type=float, default=6.0, help="end mill diameter, mm")
    ap.add_argument("--web", type=float, default=6.0, help="minimum wood bridge width, mm")
    ap.add_argument("--out", default=OUT, help="output folder (default: <repo>/designs)")
    ap.add_argument("--library", type=int, default=0, help="build N library designs instead of the daily set")
    ap.add_argument("--start", type=int, default=1, help="first library number")
    a = ap.parse_args()
    out = a.out
    if a.library:
        return build_library(a.library, a.start, out, a.tool, a.web)

    R = random.Random(a.date)
    day_dir = os.path.join(out, a.date)
    os.makedirs(day_dir, exist_ok=True)
    man_path = os.path.join(out, "manifest.json")
    manifest = json.load(open(man_path)) if os.path.exists(man_path) else []
    manifest = [m for m in manifest if m["date"] != a.date]  # re-running a day replaces it

    kinds = KINDS[:]
    R.shuffle(kinds)
    made = []
    for i in range(a.count):
        fn = kinds[i % len(kinds)]
        for _ in range(5):  # retry if a seed gives too few holes
            d = fn(R, a.tool, a.web)
            if len(d["holes"]) >= 4:
                break
        slug = f"{i + 1:02d}-{slugify(d['kind'] + '-' + d['style'])}"
        base = os.path.join(day_dir, slug)
        write_dxf(d, base + ".dxf")
        write_svg(d, base + ".svg")
        write_ai(d, base + ".ai")
        write_png(d, base + ".png")
        rel = f"designs/{a.date}/{slug}"
        made.append(dict(id=f"{a.date}-{slug}", date=a.date, title=d["title"], kind=d["kind"], style=d["style"],
                         width_mm=d["w"], height_mm=d["h"], holes=len(d["holes"]), tool_mm=a.tool, web_mm=a.web,
                         files={k: f"{rel}.{k}" for k in ("dxf", "svg", "ai", "png")}))
        print(f"  {d['title']}  ({len(d['holes'])} cut-outs)")
    manifest = made + manifest
    json.dump(manifest, open(man_path, "w"), indent=1, ensure_ascii=False)
    print(f"{len(made)} designs written to {day_dir}")


if __name__ == "__main__":
    main()
