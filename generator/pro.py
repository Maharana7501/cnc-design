#!/usr/bin/env python3
"""Pro CNC jaali designs: classic Islamic star patterns (Hankin's method) fitted to the panel,
framed compositions with a decorative border band, petal mandalas, lotus borders and fan corners.

Every design is built as "material lines" buffered to the web width; the holes are what is left,
opened with the cutter radius so a router bit of the chosen size can cut every hole.

Usage:  python generator/pro.py --samples OUT_DIR --count 18
"""
import argparse, math, os, random, sys

from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate as G  # writers

SQ3 = math.sqrt(3)


# ------------------------------------------------------------------ tilings (unit cells)
def reg(cx, cy, r, n, rot):
    return [(cx + r * math.cos(rot + 2 * math.pi * k / n), cy + r * math.sin(rot + 2 * math.pi * k / n)) for k in range(n)]


def cell_square(a):
    return (a, 0), (0, a), [reg(0, 0, a / math.sqrt(2), 4, math.pi / 4)], (0, 0)


def cell_488(a):
    w = a * (1 + math.sqrt(2))
    octo = reg(0, 0, a / (2 * math.sin(math.pi / 8)), 8, math.pi / 8)
    sq = reg(w / 2, w / 2, a / math.sqrt(2), 4, 0)
    return (w, 0), (0, w), [octo, sq], (0, 0)


def cell_hex(a):
    return (SQ3 * a, 0), (SQ3 * a / 2, 1.5 * a), [reg(0, 0, a, 6, math.pi / 6)], (0, 0)


def cell_3636(a):
    hexa = reg(0, 0, a, 6, 0)
    t1 = [hexa[0], hexa[1], (1.5 * a, SQ3 / 2 * a)]
    t2 = [hexa[1], hexa[2], (0, SQ3 * a)]
    return (2 * a, 0), (a, SQ3 * a), [hexa, t1, t2], (0, 0)


def cell_4612(a):
    # 12-gon edge a, squares and hexagons in between (truncated trihexagonal tiling)
    R12 = a / (2 * math.sin(math.pi / 12))
    ap12 = R12 * math.cos(math.pi / 12)
    d = 2 * ap12 + a  # centre distance of neighbouring 12-gons
    v1, v2 = (d, 0), (d / 2, d * SQ3 / 2)
    dod = reg(0, 0, R12, 12, math.pi / 12)
    polys = [dod]
    # squares between neighbouring 12-gons (3 per cell)
    for ang in (0, 60, 120):
        t = math.radians(ang)
        cx, cy = (d / 2) * math.cos(t), (d / 2) * math.sin(t)
        polys.append(reg(cx, cy, a / math.sqrt(2), 4, t + math.pi / 4))
    # hexagons at triangle centres (2 per cell)
    for (cx, cy) in ((d / 2, d * SQ3 / 6), (d, d * SQ3 / 3)):
        polys.append(reg(cx, cy, a, 6, 0))
    return v1, v2, polys, (0, 0)


TILINGS = {
    "Eight Point Star": (cell_488, (60, 72)),
    "Square Star Cross": (cell_square, (55, 68)),
    "Six Point Star": (cell_hex, (62, 72)),
    "Star of Hexagons": (cell_3636, (62, 72)),
}


def ccw(p):
    s = sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))
    return p if s > 0 else p[::-1]


def rot(v, t):
    c, s = math.cos(t), math.sin(t)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def ray_hit(p, d, q, e):
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + t * d[0], p[1] + t * d[1]) if t > 0 else None


def hankin(poly, theta):
    """Polygons-in-contact star motif inside one tile."""
    p = ccw(poly)
    n = len(p)
    segs = []
    mids, dirs = [], []
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        mids.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        dirs.append(((b[0] - a[0]) / L, (b[1] - a[1]) / L))
    for i in range(n):
        j = (i + 1) % n
        d1 = rot(dirs[i], theta)                       # from mid i toward vertex i+1, turned inward
        d2 = rot((-dirs[j][0], -dirs[j][1]), -theta)   # from mid j back toward vertex i+1, turned inward
        hit = ray_hit(mids[i], d1, mids[j], d2)
        if hit and Polygon(p).buffer(1e-6 + 0.02 * math.sqrt(Polygon(p).area)).contains(Point(hit)):
            segs += [LineString([mids[i], hit]), LineString([hit, mids[j]])]
    return segs


def pattern_lines(name, bounds, size, theta, centre):
    cellfn, _ = TILINGS[name]
    v1, v2, polys, _ = cellfn(size)
    minx, miny, maxx, maxy = bounds
    cx, cy = centre
    span = max(maxx - minx, maxy - miny)
    step = min(math.hypot(*v1), math.hypot(*v2))
    n = int(span / step) + 3
    lines = []
    th = math.radians(theta)
    box_ = box(minx - step, miny - step, maxx + step, maxy + step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            ox, oy = cx + i * v1[0] + j * v2[0], cy + i * v1[1] + j * v2[1]
            for poly in polys:
                pp = [(x + ox, y + oy) for x, y in poly]
                if not box_.intersects(Polygon(pp)):
                    continue
                lines += hankin(pp, th)
    return lines


# ------------------------------------------------------------------ helpers
def holes_from(region, lines, web, tool, min_area=None, rim=None):
    """region = where holes may be; lines = material centre lines (or polygons) buffered to the web."""
    mat = unary_union([g.buffer(web / 2, quad_segs=8) for g in lines])
    if rim:
        mat = unary_union([mat, region.boundary.buffer(rim, quad_segs=8)])
    free = region.difference(mat)
    tr = tool / 2
    min_area = min_area or tool * tool * 2.5
    out = []
    for g in getattr(free, "geoms", [free]):
        if g.geom_type != "Polygon" or g.is_empty:
            continue
        cut = g.buffer(-tr, quad_segs=8).buffer(tr, quad_segs=8)
        for p in getattr(cut, "geoms", [cut]):
            if p.geom_type == "Polygon" and p.area > min_area:
                out.append(Polygon(p.exterior).simplify(0.06))
    return out


def petal(cx, cy, r1, r2, ang, half, tip=1.0, n=40):
    """Pointed lotus petal from radius r1 to r2 along angle ang; half = max half-width (mm)."""
    pts_l, pts_r = [], []
    for k in range(n + 1):
        t = k / n
        r = r1 + (r2 - r1) * t
        w = half * math.sin(math.pi * t ** (0.62 + 0.25 * (1 - tip))) ** 0.85
        a = ang
        px, py = cx + r * math.cos(a), cy + r * math.sin(a)
        nx, ny = -math.sin(a), math.cos(a)
        pts_l.append((px + nx * w, py + ny * w))
        pts_r.append((px - nx * w, py - ny * w))
    pts = pts_l + pts_r[::-1]
    return LineString(pts + [pts[0]])


def ring(cx, cy, r, n=180):
    return Point(cx, cy).buffer(r, quad_segs=n // 4).exterior


def scallop(cx, cy, r, n, depth):
    pts = []
    for k in range(n * 24):
        a = 2 * math.pi * k / (n * 24)
        rr = r - depth * (1 - abs(math.cos(n * a / 2)) ** 0.6)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return Polygon(pts)


def border_band_lines(outer, inner, motif, size, R):
    """Decorative band between two nested rectangles: repeating motif fitted to each side."""
    ox0, oy0, ox1, oy1 = outer.bounds
    ix0, iy0, ix1, iy1 = inner.bounds
    bw = ix0 - ox0
    lines = [outer.exterior, inner.exterior]
    mid = box(ox0 + bw / 2, oy0 + bw / 2, ox1 - bw / 2, oy1 - bw / 2)
    def along(x0, y0, x1, y1):
        L = math.hypot(x1 - x0, y1 - y0)
        n = max(2, round(L / size))
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        st = L / n
        for k in range(n):
            px, py = x0 + ux * st * (k + 0.5), y0 + uy * st * (k + 0.5)
            ang = math.atan2(uy, ux)
            if motif == "diamond":
                q = Polygon([(-st * 0.42, 0), (0, bw * 0.34), (st * 0.42, 0), (0, -bw * 0.34)])
                lines.append(affinity.translate(affinity.rotate(q, ang, origin=(0, 0), use_radians=True), px, py).exterior)
            elif motif == "bead":
                lines.append(ring(px, py, min(st, bw) * 0.3, 48))
            elif motif == "leaf":
                lines.append(petal(px - ux * st * 0.45, py - uy * st * 0.45, 0, st * 0.9, ang, bw * 0.28))
            else:  # lens chain
                lines.append(Point(px - ux * st * 0.25, py - uy * st * 0.25).buffer(st * 0.42).intersection(
                    Point(px + ux * st * 0.25, py + uy * st * 0.25).buffer(st * 0.42)).exterior)
    c = mid.exterior.coords
    for i in range(4):
        (x0, y0), (x1, y1) = c[i], c[i + 1]
        # leave the corners for a rosette
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        along(x0 + ux * bw * 0.5, y0 + uy * bw * 0.5, x1 - ux * bw * 0.5, y1 - uy * bw * 0.5)
        lines.append(ring(x0, y0, bw * 0.3, 64))
        lines.append(G.star(x0, y0, bw * 0.3, bw * 0.15, 4, math.pi / 4))
    return lines


# ------------------------------------------------------------------ designs
def pro_panel(R, tool, web, shape=None):
    W, H = R.choice([(600, 600), (450, 900), (600, 1200), (500, 1000), (450, 450), (600, 900), (400, 800)])
    shape = shape or R.choice(["Rect", "Rect", "Arch"] if H > W else ["Rect"])
    frame = 30 if min(W, H) < 500 else 40
    web = max(web, 7.0)
    if shape == "Arch":
        panel = unary_union([box(0, 0, W, H - W / 2), Point(W / 2, H - W / 2).buffer(W / 2, quad_segs=64)])
    else:
        panel = box(0, 0, W, H)
    lines = []
    band = R.random() < 0.65 and shape == "Rect"
    if band:
        bw = R.choice([45, 55]) if min(W, H) >= 500 else 40
        outer_in = box(frame, frame, W - frame, H - frame)
        field = box(frame + bw, frame + bw, W - frame - bw, H - frame - bw)
        lines += border_band_lines(outer_in, field, R.choice(["diamond", "bead", "leaf", "lens"]), bw * 1.1, R)
        hole_region = outer_in
    else:
        field = panel.buffer(-frame, join_style=2 if shape == "Rect" else 1)
        hole_region = field
    name = R.choice(list(TILINGS))
    lo, hi = TILINGS[name][1]
    theta = R.uniform(lo, hi)
    fx0, fy0, fx1, fy1 = field.bounds
    fw = fx1 - fx0
    # fit an integer number of repeats across the field width, centred
    v1, _, _, _ = TILINGS[name][0](1.0)
    unit = v1[0]
    reps = R.choice([2, 3, 4]) if fw < 450 else R.choice([3, 4, 5])
    if name == "Square Star Cross":
        reps *= 2
    size = fw / reps / unit
    centre = ((fx0 + fx1) / 2, (fy0 + fy1) / 2)
    pl = pattern_lines(name, field.bounds, size, theta, centre)
    clip = field.buffer(web)
    lines += [g for g in (l.intersection(clip) for l in pl) if not g.is_empty]
    lines.append(field.exterior)
    holes = holes_from(hole_region, lines, web, tool)
    label = "Arch Door Jaali" if shape == "Arch" else "Jaali Panel"
    style = f"{name}" + (" with border" if band else "")
    return dict(kind="Pro Jaali Panel" if shape == "Rect" else "Pro Arch Jaali", style=style, w=W, h=H,
                outline=[panel], holes=holes, title=f"{label} · {style} · {W}×{H} mm")


def pro_mandala(R, tool, web):
    D = R.choice([450, 600, 750, 900])
    r0 = D / 2
    cx = cy = r0
    n = R.choice([8, 12, 16]) if D >= 600 else R.choice([8, 12])
    web = max(web, 7.0)
    scal = R.random() < 0.6
    outline = scallop(cx, cy, r0, n * 2, r0 * 0.035) if scal else Point(cx, cy).buffer(r0, quad_segs=64)
    rim = 26 if D < 600 else 32
    region = outline.buffer(-rim)
    rin = r0 - rim
    lines = [region.exterior]
    # centre rosette
    c1 = rin * 0.18
    lines += [ring(cx, cy, c1), G.star(cx, cy, c1 * 0.85, c1 * 0.45, n // 2 if n > 8 else n, 0)]
    # layer 1: big lotus petals
    r_a, r_b = c1, rin * R.uniform(0.55, 0.62)
    for k in range(n):
        a = 2 * math.pi * k / n
        lines.append(petal(cx, cy, r_a, r_b, a, (r_a + r_b) / 2 * math.pi / n * 0.85))
    # layer 2: offset petals peeking between
    for k in range(n):
        a = 2 * math.pi * (k + 0.5) / n
        lines.append(petal(cx, cy, r_a * 1.4, r_b * 0.85, a, (r_a + r_b) / 2 * math.pi / n * 0.45))
    lines.append(ring(cx, cy, r_b + web * 0.5))
    # layer 3: band of small motifs
    r_c = rin * 0.83
    m = n * 2
    style = R.choice(["drops", "arches", "beads"])
    for k in range(m):
        a = 2 * math.pi * k / m
        if style == "drops":
            lines.append(petal(cx, cy, r_b + web * 2, r_c, a, (r_b + r_c) / 2 * math.pi / m * 0.75))
        elif style == "arches":
            lines.append(petal(cx, cy, r_b + web * 2, r_c, a, (r_b + r_c) / 2 * math.pi / m * 0.95, tip=0.3))
        else:
            rr = (r_c - r_b) * 0.36
            lines.append(ring(cx + (r_b + r_c) / 2 * math.cos(a), cy + (r_b + r_c) / 2 * math.sin(a), rr, 64))
    lines.append(ring(cx, cy, r_c + web * 0.5))
    # outer band: tiny drops between rim and band
    m2 = n * 4 if D >= 600 else n * 2
    for k in range(m2):
        a = 2 * math.pi * (k + 0.5) / m2
        lines.append(petal(cx, cy, r_c + web * 1.6, rin - web * 0.6, a, (r_c + rin) / 2 * math.pi / m2 * 0.7))
    holes = holes_from(region, lines, web, tool)
    st = f"{n}-fold lotus" + (" scalloped" if scal else "")
    return dict(kind="Pro Mandala Jaali", style=st, w=D, h=D, outline=[outline], holes=holes,
                title=f"Mandala Jaali · {st} · Ø{D} mm")


def pro_border(R, tool, web):
    L, Hh = R.choice([(1200, 150), (1200, 200), (900, 150), (1000, 180)])
    edge = 20
    web = max(web, 6.5)
    panel = box(0, 0, L, Hh)
    inner = box(edge, edge, L - edge, Hh - edge)
    ih = Hh - 2 * edge
    cy = Hh / 2
    style = R.choice(["Lotus repeat", "Pointed arches", "Leaf vine", "Star strip"])
    lines = [inner.exterior]
    if style == "Star strip":
        name = R.choice(["Eight Point Star", "Square Star Cross", "Six Point Star"])
        v1, _, _, _ = TILINGS[name][0](1.0)
        reps = round((L - 2 * edge) / ih)
        size = (L - 2 * edge) / reps / v1[0]
        lo, hi = TILINGS[name][1]
        pl = pattern_lines(name, inner.bounds, size, R.uniform(lo, hi), (L / 2, cy))
        lines += [g for g in (l.intersection(inner.buffer(web)) for l in pl) if not g.is_empty]
        style = f"{name} strip"
    else:
        step = ih * (1.0 if style != "Leaf vine" else 1.3)
        n = round((L - 2 * edge) / step)
        step = (L - 2 * edge) / n
        for k in range(n):
            x = edge + step * (k + 0.5)
            if style == "Lotus repeat":
                base = edge + web
                for da, sc in ((0, 1.0), (-0.55, 0.75), (0.55, 0.75)):
                    lines.append(petal(x, base, 0, ih * 0.92 * sc, math.pi / 2 + da, step * 0.16 * sc))
                lines.append(ring(x + step / 2, Hh - edge - ih * 0.18, ih * 0.1, 40))
            elif style == "Pointed arches":
                w = step * 0.4
                def arch(wd, base, top):
                    p = [(x - wd, base), (x - wd, cy)]
                    for t_ in range(1, 31):
                        a = math.pi * t_ / 30
                        p.append((x - wd * math.cos(a), cy + (top - cy) * math.sin(a) ** 0.65))
                    p.append((x + wd, base))
                    return LineString(p + [p[0]])
                lines.append(arch(w, edge, Hh - edge - web * 0.6))
                lines.append(arch(w * 0.55, edge + ih * 0.12, cy + ih * 0.3))
                lines.append(ring(x + step / 2, Hh - edge - ih * 0.16, ih * 0.09, 40))
                lines.append(ring(x + step / 2, edge + ih * 0.16, ih * 0.09, 40))
            else:  # leaf vine
                ang = math.radians(35) if k % 2 else math.radians(-35)
                lines.append(petal(x - step * 0.3, cy, 0, step * 0.6, ang, ih * 0.16))
        if style == "Leaf vine":
            lines.append(LineString([(xx, cy + ih * 0.12 * math.sin(2 * math.pi * (xx - edge) / step))
                                     for xx in [edge + i * 2.0 for i in range(int((L - 2 * edge) / 2) + 1)]]))
    holes = holes_from(inner, lines, web, tool)
    return dict(kind="Pro Border Jaali", style=style, w=L, h=Hh, outline=[panel], holes=holes,
                title=f"Border Jaali · {style} · {L}×{Hh} mm")


def pro_corner(R, tool, web):
    """Quarter-mandala corner bracket: frame, inner fan, petal band and drop band."""
    S = R.choice([300, 350, 400, 450])
    web = max(web, 6.5)
    n = R.choice([4, 5, 6])
    scal = R.random() < 0.6
    pts = [(0, 0)]
    N = 240
    for k in range(N + 1):
        a = (math.pi / 2) * k / N
        rr = S - (S * 0.035 * (1 - abs(math.cos(n * 2 * a))) if scal else 0)
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    shape = Polygon(pts)
    fr = 16
    region = shape.buffer(-fr, join_style=1)
    rin = S - fr
    lines = [region.exterior]
    r1, r2, r3 = rin * 0.2, rin * 0.62, rin * 0.84
    lines += [ring(0, 0, r1, 240), ring(0, 0, r2, 360), ring(0, 0, r3, 360)]
    q = math.pi / 2
    # inner fan: n blades
    for k in range(n):
        a = q * (k + 0.5) / n
        lines.append(petal(0, 0, r1 + web, r2 - web * 0.5, a, (r1 + r2) / 2 * q / n * 0.42))
    # small petals between blades
    for k in range(1, n):
        a = q * k / n
        lines.append(petal(0, 0, r1 + web * 3, r2 * 0.78, a, (r1 + r2) / 2 * q / n * 0.16))
    # middle band: 2n drops or beads
    m = 2 * n
    beads = R.random() < 0.5
    for k in range(m):
        a = q * (k + 0.5) / m
        if beads:
            lines.append(ring((r2 + r3) / 2 * math.cos(a), (r2 + r3) / 2 * math.sin(a), (r3 - r2) * 0.3, 60))
        else:
            lines.append(petal(0, 0, r2 + web * 1.2, r3 - web * 0.6, a, (r2 + r3) / 2 * q / m * 0.38))
    # outer band: 3n small drops
    m2 = 3 * n
    for k in range(m2):
        a = q * (k + 0.5) / m2
        lines.append(petal(0, 0, r3 + web * 1.1, rin - web * 0.4, a, (r3 + rin) / 2 * q / m2 * 0.35))
    holes = holes_from(region, lines, web, tool)
    st = f"{n}-blade fan" + (" scalloped" if scal else "")
    return dict(kind="Pro Corner Bracket", style=st, w=S, h=S, outline=[shape], holes=holes,
                title=f"Corner Bracket Jaali · {st} · {S}×{S} mm")


def pro_medallion_panel(R, tool, web):
    """Rect panel: star-pattern field with a central mandala medallion."""
    d = pro_panel(R, tool, web, shape="Rect")
    W, H = d["w"], d["h"]
    rr = min(W, H) * 0.26
    cx, cy = W / 2, H / 2
    web = max(web, 7.0)
    disc = Point(cx, cy).buffer(rr + web, quad_segs=48)
    keep = []
    tr = tool / 2
    for h in d["holes"]:
        if not h.intersects(disc):
            keep.append(h)
            continue
        cut = h.difference(disc).buffer(-tr, quad_segs=8).buffer(tr, quad_segs=8)
        for g in getattr(cut, "geoms", [cut]):
            if g.geom_type == "Polygon" and g.area > tool * tool * 2.5:
                keep.append(Polygon(g.exterior).simplify(0.06))
    reg_ = Point(cx, cy).buffer(rr, quad_segs=48)
    n = 12
    lines = [ring(cx, cy, rr)]
    c1 = rr * 0.22
    lines += [ring(cx, cy, c1), G.star(cx, cy, c1 * 0.8, c1 * 0.4, 6, 0)]
    for k in range(n):
        a = 2 * math.pi * k / n
        lines.append(petal(cx, cy, c1, rr * 0.92, a, rr * 0.55 * math.pi / n * 0.8))
    keep += holes_from(reg_.buffer(-web), lines, web, tool)
    d["holes"] = keep
    d["style"] = d["style"] + " + medallion"
    d["title"] = f"Jaali Panel · {d['style']} · {W}×{H} mm"
    return d


PRO_KINDS = [(pro_panel, 30), (pro_medallion_panel, 15), (pro_mandala, 25), (pro_border, 15), (pro_corner, 15)]


def make(R, tool=6.0, web=7.0):
    fn = R.choices([f for f, _ in PRO_KINDS], weights=[w for _, w in PRO_KINDS])[0]
    for _ in range(6):
        d = fn(R, tool, web)
        area = sum(o.area for o in d["outline"])
        if len(d["holes"]) >= 8 and 0.22 < sum(h.area for h in d["holes"]) / area < 0.62:
            return d
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", required=True)
    ap.add_argument("--count", type=int, default=18)
    ap.add_argument("--seed", default="pro")
    a = ap.parse_args()
    os.makedirs(a.samples, exist_ok=True)
    order = [pro_panel, pro_medallion_panel, pro_mandala, pro_border, pro_corner]
    for i in range(a.count):
        R = random.Random(f"{a.seed}-{i}")
        fn = order[i % len(order)]
        d = None
        for _ in range(6):
            d = fn(R, 6.0, 7.0)
            area = sum(o.area for o in d["outline"])
            if len(d["holes"]) >= 8 and 0.2 < sum(h.area for h in d["holes"]) / area < 0.65:
                break
        slug = f"{i + 1:02d}-{G.slugify(d['kind'] + '-' + d['style'])}"
        base = os.path.join(a.samples, slug)
        G.write_png(d, base + ".png", size=700)
        G.write_dxf(d, base + ".dxf")
        print(slug, len(d["holes"]), round(sum(h.area for h in d["holes"]) / sum(o.area for o in d["outline"]), 2))


if __name__ == "__main__":
    main()


# ------------------------------------------------------------------ parametric flat-pack furniture
def dogbone_rect(x0, y0, x1, y1, r):
    """Rectangular mortise with a dog-bone at every corner so a square tab fits."""
    rect = box(x0, y0, x1, y1)
    return unary_union([rect] + [Point(x, y).buffer(r, quad_segs=8) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])


def open_slot(part, x0, y0, x1, y1, r, bottom_y):
    """Cut an open slot (x0..x1, y0..y1) with dog-bones at its closed end (bottom_y)."""
    cut = unary_union([box(x0, y0, x1, y1), Point(x0, bottom_y).buffer(r, quad_segs=8), Point(x1, bottom_y).buffer(r, quad_segs=8)])
    return part.difference(cut)


def place(parts, gap=25):
    """Pack parts in rows (tallest first) so the sheet stays roughly square."""
    sizes = [(p["shape"].bounds[2] - p["shape"].bounds[0], p["shape"].bounds[3] - p["shape"].bounds[1]) for p in parts]
    total = sum((w + gap) * (h + gap) for w, h in sizes)
    target = max(max(w for w, _ in sizes), math.sqrt(total) * 1.3)
    order = sorted(range(len(parts)), key=lambda k: -sizes[k][1])
    out = []
    x = y = rowh = 0
    for k in order:
        p, (w, h) = parts[k], sizes[k]
        if x > 0 and x + w > target:
            x, y, rowh = 0, y + rowh + gap, 0
        b = p["shape"].bounds
        dx, dy = x - b[0], y - b[1]
        out.append(dict(shape=affinity.translate(p["shape"], dx, dy),
                        holes=[affinity.translate(h_, dx, dy) for h_ in p.get("holes", [])]))
        x += w + gap
        rowh = max(rowh, h)
    W = max(q["shape"].bounds[2] for q in out)
    H = max(q["shape"].bounds[3] for q in out)
    return out, round(W), round(H)


def as_design(parts, kind, style, title_extra):
    laid, W, H = place(parts)
    outline, holes = [], []
    for q in laid:
        sh = q["shape"]
        for g in getattr(sh, "geoms", [sh]):
            outline.append(Polygon(g.exterior).simplify(0.05))
            holes += [Polygon(i).simplify(0.05) for i in g.interiors]
        for h in q["holes"]:
            for g in getattr(h, "geoms", [h]):
                holes.append(Polygon(g.exterior).simplify(0.05))
    return dict(kind=kind, style=style, w=W, h=H, outline=outline, holes=holes, title=f"{kind} · {style} · {title_extra}")


def fp_stool(R, tool, web, table=False):
    t = R.choice([12, 15, 18])
    c = 0.3  # fit clearance
    r = tool / 2
    if table:
        H, top, Wb = R.choice([500, 550, 600]), R.choice([400, 450, 500]), None
    else:
        H, top, Wb = R.choice([380, 420, 450]), R.choice([300, 320, 350]), None
    h = H - t                      # leg height under the top
    Wb = top * 0.95                # foot span
    Wt = top * 0.62                # leg width at the top
    tab_w, tab_x = 40, Wt * 0.3
    def leg(slot_from_top):
        pts = [(-Wb / 2, 0), (Wb / 2, 0), (Wt / 2, h), (tab_x + tab_w / 2, h), (tab_x + tab_w / 2, h + t),
               (tab_x - tab_w / 2, h + t), (tab_x - tab_w / 2, h), (-tab_x + tab_w / 2, h), (-tab_x + tab_w / 2, h + t),
               (-tab_x - tab_w / 2, h + t), (-tab_x - tab_w / 2, h), (-Wt / 2, h)]
        p = Polygon(pts)
        arch_h = h * 0.22
        arch = Point(0, 0).buffer(1, quad_segs=32)
        arch = affinity.scale(arch, Wb * 0.32, arch_h, origin=(0, 0))
        p = p.difference(arch)
        hw = (t + c) / 2
        if slot_from_top:
            p = open_slot(p, -hw, h / 2, hw, h + t + 1, r, h / 2)
        else:
            p = open_slot(p, -hw, -1, hw, h / 2, r, h / 2)
        # decorative cut-out: a pointed window in each half
        holes = []
        for sx in (-1, 1):
            cx = sx * (Wt + Wb) / 4 * 0.55
            win = petal(cx, h * 0.33, 0, h * 0.42, math.pi / 2, Wb * 0.07)
            holes.append(Polygon(win.coords))
        return dict(shape=p, holes=holes)
    if table:
        topp = box(-top / 2, -top / 2, top / 2, top / 2).buffer(-20, join_style=1).buffer(20, join_style=1)
    else:
        topp = Point(0, 0).buffer(top / 2, quad_segs=48)
    mort = []
    for a in (0, 90):
        for sx in (-1, 1):
            mt = dogbone_rect(sx * tab_x - (tab_w + c) / 2, -(t + c) / 2, sx * tab_x + (tab_w + c) / 2, (t + c) / 2, r)
            mort.append(affinity.rotate(mt, a, origin=(0, 0)))
    parts = [dict(shape=topp, holes=mort), leg(True), leg(False)]
    kind = "Flat-pack Side Table" if table else "Flat-pack Stool"
    return as_design(parts, kind, f"cross-slot, {t} mm sheet", f"H {H} mm, top {top} mm")


def fp_shelf(R, tool, web):
    t = R.choice([12, 15, 18])
    c, r = 0.3, tool / 2
    H, D, L = R.choice([600, 750, 900]), R.choice([180, 220, 250]), R.choice([450, 600, 750])
    n = 3 if H < 750 else 4
    tab_w = D * 0.3
    gaps = [H * (k + 0.5) / n for k in range(n)]
    ys = [t * 2 + (H - t * 4) * k / (n - 1) for k in range(n)]
    def side():
        p = Polygon([(0, 0), (D, 0), (D, H - D * 0.6), (D * 0.2, H), (0, H)])
        p = p.union(Point(D * 0.2, H - D * 0.2).buffer(D * 0.2, quad_segs=24)).intersection(box(0, 0, D, H))
        p = p.difference(box(D * 0.3, -1, D * 0.7, D * 0.12).union(Point(D * 0.5, D * 0.12).buffer(D * 0.2, quad_segs=24)).intersection(box(D * 0.3, -1, D * 0.7, D * 0.25)))
        holes = []
        for y in ys:
            for xc in (D * 0.25, D * 0.75):
                holes.append(dogbone_rect(xc - (tab_w + c) / 2, y - (t + c) / 2, xc + (tab_w + c) / 2, y + (t + c) / 2, r))
        return dict(shape=p, holes=holes)
    def shelf():
        pts = [(0, 0), (L, 0), (L, D * 0.25 - tab_w / 2), (L + t, D * 0.25 - tab_w / 2), (L + t, D * 0.25 + tab_w / 2),
               (L, D * 0.25 + tab_w / 2), (L, D * 0.75 - tab_w / 2), (L + t, D * 0.75 - tab_w / 2), (L + t, D * 0.75 + tab_w / 2),
               (L, D * 0.75 + tab_w / 2), (L, D), (0, D), (0, D * 0.75 + tab_w / 2), (-t, D * 0.75 + tab_w / 2),
               (-t, D * 0.75 - tab_w / 2), (0, D * 0.75 - tab_w / 2), (0, D * 0.25 + tab_w / 2), (-t, D * 0.25 + tab_w / 2),
               (-t, D * 0.25 - tab_w / 2), (0, D * 0.25 - tab_w / 2)]
        return dict(shape=Polygon(pts))
    parts = [side(), side()] + [shelf() for _ in range(n)]
    return as_design(parts, "Flat-pack Wall Shelf", f"{n} shelves, {t} mm sheet", f"{L}×{H}×{D} mm")


FURNITURE = [fp_stool, lambda R, tool, web: fp_stool(R, tool, web, table=True), fp_shelf]


# ------------------------------------------------------------------ seamless repeat patterns
def _lattice_lines(cell_lines, v1, v2, window):
    """Repeat a list of geometries over lattice v1, v2 until window is covered."""
    minx, miny, maxx, maxy = window
    step = min(math.hypot(*v1), math.hypot(*v2))
    n = int(max(maxx - minx, maxy - miny) / step) + 4
    W = box(*window)
    out = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            ox, oy = i * v1[0] + j * v2[0], i * v1[1] + j * v2[1]
            for g in cell_lines:
                t = affinity.translate(g, ox, oy)
                if t.intersects(W):
                    out.append(t)
    return out


def pattern_family(R, fam, a):
    """Return (period_x, period_y, lattice v1, v2, cell geometries, style)."""
    tl = dict(TILINGS, **{"Twelve Point Rosette": (cell_4612, (60, 68))})
    if fam in tl:
        v1, v2, polys, _ = tl[fam][0](a / 2.2 if fam == "Twelve Point Rosette" else a)
        lo, hi = tl[fam][1]
        th = math.radians(R.uniform(lo, hi))
        segs = []
        for p in polys:
            segs += hankin(p, th)
        if v2[0] == 0:
            px, py = v1[0], v2[1]
        else:
            px, py = v1[0], 2 * v2[1]
        return px, py, v1, v2, segs, fam
    if fam == "Flower of Life":
        v1, v2 = (a, 0), (a / 2, a * SQ3 / 2)
        return a, a * SQ3, v1, v2, [ring(0, 0, a, 120)], fam
    if fam == "Quatrefoil":
        r = a * R.uniform(0.5, 0.56)
        return a, a, (a, 0), (0, a), [ring(0, 0, r, 120), ring(a / 2, a / 2, r, 120)], fam
    if fam == "Fish Scale":
        return a, a, (a, 0), (a / 2, a / 2), [ring(0, 0, a * 0.5 * 1.42, 120)], fam
    if fam == "Lotus Lattice":
        g = [petal(0, 0, 0, a * 0.5, math.pi / 2 * k, a * 0.17) for k in range(4)]
        g += [ring(a / 2, a / 2, a * 0.12, 48)]
        return a, a, (a, 0), (0, a), g, fam
    raise ValueError(fam)


PATTERN_FAMS = ["Eight Point Star", "Six Point Star", "Star of Hexagons", "Twelve Point Rosette",
                "Square Star Cross", "Flower of Life", "Quatrefoil", "Fish Scale", "Lotus Lattice"]


def pro_pattern(R, tool, web, fam=None):
    """A seamless repeat tile: put tiles side by side and the pattern continues with no seam."""
    fam = fam or R.choice(PATTERN_FAMS)
    web = max(web, R.choice([6.5, 7.0, 8.0, 9.0, 10.0]))
    hank = fam in TILINGS or fam == "Twelve Point Rosette"
    a = R.choice([40, 45, 50, 55, 60, 65, 70]) if hank else R.choice(range(70, 170, 10))
    if fam == "Twelve Point Rosette":
        a = R.choice([75, 80, 90, 100, 110])
    target = R.choice([240, 300, 360, 420])
    px, py, v1, v2, cell, style = pattern_family(R, fam, a)
    kx = max(1, round(target / px))
    ky = max(1, round(target / py))
    TW, TH = px * kx, py * ky
    tile = box(0, 0, TW, TH)
    big = (-px, -py, TW + px, TH + py)
    lines = [g for g in (l.intersection(box(*big)) for l in _lattice_lines(cell, v1, v2, big)) if not g.is_empty]
    holes_all = holes_from(box(*big), lines, web, tool)
    inner, cuts = [], []
    for h in holes_all:
        if not h.intersects(tile):
            continue
        if tile.buffer(-0.01).contains(h):
            inner.append(h)
        else:
            cuts.append(h)
    outline = tile.difference(unary_union(cuts)) if cuts else tile
    outs = [Polygon(g.exterior).simplify(0.06) for g in getattr(outline, "geoms", [outline]) if g.area > tool * tool * 3]
    for g in getattr(outline, "geoms", [outline]):
        inner += [Polygon(i).simplify(0.06) for i in g.interiors]
    return dict(kind="Seamless Pattern Tile", style=style, w=round(TW, 2), h=round(TH, 2), outline=outs, holes=inner,
                title=f"Seamless Pattern Tile · {style} · {TW:.1f}×{TH:.1f} mm repeat")


# ------------------------------------------------------------------ phone stands (flat-pack)
def _rot_rect(cx, cy, length, width, ang, r):
    """Mortise of given length (along ang) and width, dog-bones at the corners."""
    m = dogbone_rect(-length / 2, -width / 2, length / 2, width / 2, r)
    return affinity.translate(affinity.rotate(m, ang, origin=(0, 0), use_radians=True), cx, cy)


def fp_phone_stand(R, tool, web, style=None):
    style = style or R.choice(["Simple", "Jaali back", "Mandala back", "Desk organizer"])
    tool = 3.175  # small parts: 1/8 inch (3 mm) bit
    t = R.choice([12, 15, 18])
    c, r = 0.3, tool / 2
    web = max(web, 6.0)
    Wp = R.choice([80, 90, 100])            # inner width (phone width side)
    Lb = R.choice([130, 150, 170])          # back plate length
    al = math.radians(R.choice([62, 65, 68]))
    lip = t + 8                             # lip block depth
    gap = 14                                # room for the phone + case
    tray = 70 if style == "Desk organizer" else 0
    ux, uy = math.cos(al), math.sin(al)     # up the backrest, leaning back
    nx, ny = math.sin(al), -math.cos(al)    # behind the backrest
    seat = 16
    T = tray
    Fx = T + lip + gap
    Gt = (Fx + ux * Lb, seat + uy * Lb)
    band = t + 4 + 14
    Bt = (Gt[0] + nx * band, Gt[1] + ny * band)
    pts = [(0, 0)]
    if T:
        pts += [(0, 40), (T, 40)]
    else:
        pts += [(0, seat + 16)]
    pts += [(T + lip, seat + 16), (T + lip, seat), (Fx, seat), Gt, Bt, (Bt[0] + 6, 0)]
    side = Polygon(pts).buffer(4, join_style=1).buffer(-4, join_style=1).buffer(-2, join_style=1).buffer(2, join_style=1)
    holes_side = []
    tab_w = 28
    off = 4 + t / 2
    for f in (0.25, 0.72):
        px, py = Fx + ux * Lb * f + nx * off, seat + uy * Lb * f + ny * off
        holes_side.append(_rot_rect(px, py, tab_w + c, t + c, al, r))
    lx = T + lip / 2
    holes_side.append(dogbone_rect(lx - (t + c) / 2, seat + 2 - c / 2, lx + (t + c) / 2, seat + 14 + c / 2, r))
    if T:
        holes_side.append(dogbone_rect(T / 2 - 20 - c / 2, 6, T / 2 + 20 + c / 2, 6 + t + c, r))
    # open frame: hollow the wedge, keeping solid wood round every joint
    keep = unary_union([h.buffer(9) for h in holes_side] + [box(-1, -1, T + lip + gap + 10, seat + 20)])
    hollow = side.buffer(-12, join_style=2).difference(keep).buffer(-5).buffer(5)
    for g in getattr(hollow, "geoms", [hollow]):
        if g.geom_type == "Polygon" and g.area > 500:
            holes_side.append(Polygon(g.exterior).simplify(0.05))
    side_part = dict(shape=side, holes=holes_side)
    # back plate: Wp wide, Lb long, tabs t long into each side
    plate = box(0, 0, Wp, Lb).buffer(-12, join_style=1).buffer(12, join_style=1).union(box(0, 0, Wp, 20))
    for f in (0.25, 0.72):
        y = Lb * f
        plate = plate.union(box(-t, y - tab_w / 2, 0, y + tab_w / 2)).union(box(Wp, y - tab_w / 2, Wp + t, y + tab_w / 2))
    ph = [unary_union([Point(Wp / 2, 26).buffer(7, quad_segs=16), box(Wp / 2 - 5, -1, Wp / 2 + 5, 26)])]  # cable slot
    plate = plate.difference(ph[0])
    ph = []
    deco = box(10, 44, Wp - 10, Lb - 10)
    if style == "Jaali back":
        name = R.choice(["Eight Point Star", "Six Point Star", "Star of Hexagons"])
        lo, hi = TILINGS[name][1]
        size = (Wp - 20) / 2 / TILINGS[name][0](1.0)[0][0]
        pl = pattern_lines(name, deco.bounds, size, R.uniform(lo, hi), (Wp / 2, (44 + Lb - 10) / 2))
        lines = [g for g in (l.intersection(deco.buffer(web)) for l in pl) if not g.is_empty] + [deco.exterior]
        ph += holes_from(deco, lines, 4.0, tool)
    elif style == "Mandala back":
        cx, cy, rr = Wp / 2, (44 + Lb - 10) / 2, min(Wp - 20, Lb - 54) / 2
        n = R.choice([8, 12])
        lines = [ring(cx, cy, rr), ring(cx, cy, rr * 0.25), G.star(cx, cy, rr * 0.22, rr * 0.11, n // 2, 0)]
        for k in range(n):
            a = 2 * math.pi * k / n
            lines.append(petal(cx, cy, rr * 0.25, rr * 0.95, a, rr * 0.75 * math.pi / n * 0.8))
        ph += holes_from(Point(cx, cy).buffer(rr, quad_segs=48), lines, 4.0, tool)
    elif style == "Desk organizer" or style == "Simple":
        # three slim slots
        for dx in (-0.25, 0, 0.25):
            x = Wp / 2 + dx * Wp
            ph.append(unary_union([box(x - 5, 60, x + 5, Lb - 30), Point(x, 60).buffer(5, quad_segs=16),
                                   Point(x, Lb - 30).buffer(5, quad_segs=16)]))
    plate_part = dict(shape=plate, holes=ph)
    # lip bar: Wp wide, 16 high, tabs into the side mortises, cable notch
    bar = box(0, 0, Wp, 16).union(box(-t, 2, 0, 14)).union(box(Wp, 2, Wp + t, 14))
    bar = bar.difference(unary_union([box(Wp / 2 - 6, 6, Wp / 2 + 6, 17), Point(Wp / 2, 6).buffer(6, quad_segs=16)]))
    parts = [side_part, dict(shape=affinity.scale(side, -1, 1), holes=[affinity.scale(h, -1, 1, origin=side.centroid) for h in []]),
             plate_part, dict(shape=bar)]
    # mirrored side (same part cut twice is fine; draw two copies)
    parts[1] = dict(shape=side, holes=holes_side)
    if tray:
        floor = box(0, 0, Wp, T - 12).union(box(-t, (T - 12) / 2 - 20, 0, (T - 12) / 2 + 20)).union(box(Wp, (T - 12) / 2 - 20, Wp + t, (T - 12) / 2 + 20))
        parts.append(dict(shape=floor))
    d = as_design(parts, "Flat-pack Mobile Stand", f"{style}, {t} mm sheet, 3 mm bit", f"{Wp} mm wide")
    return d


PHONE_STYLES = ["Simple", "Jaali back", "Mandala back", "Desk organizer"]
