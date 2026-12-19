"""More variety for the pro generator: new seamless pattern families, richer mandala, border and corner."""
import math
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

import generate as G
import pro
from pro import TILINGS, holes_from, petal, ring, scallop, reg, _lattice_lines, SQ3


# ------------------------------------------------------------------ new pattern families
def _curve(f, y0, y1, n=60):
    return LineString([(f(y0 + (y1 - y0) * k / n), y0 + (y1 - y0) * k / n) for k in range(n + 1)])


def fam_ogee(R, a):
    h = a * R.uniform(1.2, 1.6)
    amp = a / 2
    c1 = _curve(lambda y: amp * math.sin(2 * math.pi * y / h), 0, h)
    c2 = _curve(lambda y: -amp * math.sin(2 * math.pi * y / h), 0, h)
    g = [c1, c2]
    if R.random() < 0.5:
        g.append(ring(0, 0, a * R.uniform(0.08, 0.14), 40))
    return a, h, (a, 0), (0, h), g, "Ogee Lattice"


def fam_trellis(R, a):
    g = [LineString([(-a / 2, -a / 2), (a / 2, a / 2)]), LineString([(-a / 2, a / 2), (a / 2, -a / 2)])]
    r = a * R.uniform(0.16, 0.3)
    g.append(ring(0, 0, r, 80))
    if R.random() < 0.5:
        g.append(ring(0, 0, r * 0.55, 60))
    return a, a, (a, 0), (0, a), g, "Trellis Rings"


def fam_honeycomb(R, a):
    hexa = reg(0, 0, a / SQ3, 6, math.pi / 2)
    g = [LineString(hexa + [hexa[0]])]
    if R.random() < 0.6:
        rr = a * R.uniform(0.14, 0.24)
        g.append(ring(0, 0, rr, 60))
        g += [LineString([(rr * math.cos(math.atan2(y, x)), rr * math.sin(math.atan2(y, x))), (x, y)]) for x, y in hexa]
    return a, a * SQ3, (a, 0), (a / 2, a * SQ3 / 2), g, "Honeycomb"


def fam_circle_weave(R, a):
    return a, a * SQ3, (a, 0), (a / 2, a * SQ3 / 2), [ring(0, 0, a * R.uniform(0.56, 0.74), 120)], "Circle Weave"


def fam_six_petal(R, a):
    w = a * R.uniform(0.11, 0.16)
    g = [petal(0, 0, 0, a * 0.5, math.pi / 3 * k, w) for k in range(6)]
    g.append(ring(0, 0, a * 0.09, 40))
    return a, a * SQ3, (a, 0), (a / 2, a * SQ3 / 2), g, "Six Petal Lattice"


def fam_diamond_leaf(R, a):
    w = a * R.uniform(0.12, 0.18)
    g = [petal(0, 0, 0, a * 0.7, math.pi / 4 + math.pi / 2 * k, w) for k in range(4)]
    return a, a, (a, 0), (0, a), g, "Diamond Leaf"


NEW_FAMS = {"Ogee Lattice": fam_ogee, "Trellis Rings": fam_trellis, "Honeycomb": fam_honeycomb,
            "Circle Weave": fam_circle_weave, "Six Petal Lattice": fam_six_petal, "Diamond Leaf": fam_diamond_leaf}

_orig_family = pro.pattern_family


def pattern_family(R, fam, a):
    if fam in NEW_FAMS:
        return NEW_FAMS[fam](R, a)
    return _orig_family(R, fam, a)


pro.pattern_family = pattern_family
for _f in NEW_FAMS:
    if _f not in pro.PATTERN_FAMS:
        pro.PATTERN_FAMS.append(_f)
ALL_FAMS = list(pro.PATTERN_FAMS)


def fill_band(R, region, fam, a, centre):
    """Lines of pattern family `fam` (cell size a) covering region, centred at centre."""
    px, py, v1, v2, cell, style = pattern_family(R, fam, a)
    cell = [affinity.translate(g, centre[0], centre[1]) for g in cell]
    out = []
    for l in _lattice_lines(cell, v1, v2, region.bounds):
        l = l.intersection(region.buffer(10))
        if not l.is_empty:
            out.append(l)
    return out, style


# ------------------------------------------------------------------ mandala with many more options
def pro_mandala2(R, tool, web):
    D = R.choice([400, 450, 500, 600, 700, 750, 800, 900, 1000])
    r0 = D / 2
    cx = cy = r0
    n = R.choice([6, 8, 10, 12, 16, 20, 24]) if D >= 600 else R.choice([6, 8, 10, 12])
    web = max(web, R.choice([6.5, 7.0, 8.0]))
    edge = R.choice(["round", "scalloped", "scalloped", "pointed"])
    if edge == "round":
        outline = Point(cx, cy).buffer(r0, quad_segs=64)
    elif edge == "scalloped":
        outline = scallop(cx, cy, r0, n * R.choice([1, 2, 3]), r0 * R.uniform(0.025, 0.05))
    else:
        k = n * 2
        pts = []
        for i in range(k * 12):
            t = 2 * math.pi * i / (k * 12)
            rr = r0 - r0 * 0.045 * abs(math.sin(k * t / 2)) ** 0.5
            pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
        outline = Polygon(pts)
    rim = R.choice([22, 26, 30, 34]) if D >= 600 else R.choice([18, 22, 26])
    region = outline.buffer(-rim)
    rin = r0 - rim
    lines = [region.exterior]
    centre = R.choice(["star", "flower", "pattern"])
    c1 = rin * R.uniform(0.14, 0.24)
    lines.append(ring(cx, cy, c1))
    if centre == "star":
        lines.append(G.star(cx, cy, c1 * 0.85, c1 * 0.45, n // 2 if n > 8 else n, 0))
    elif centre == "flower":
        for k in range(n // 2 if n > 8 else n):
            lines.append(petal(cx, cy, 0, c1 * 0.9, 2 * math.pi * k / (n // 2 if n > 8 else n), c1 * 0.22))
    else:
        disc = Point(cx, cy).buffer(c1 - web)
        pl, _ = fill_band(R, disc, R.choice(["Eight Point Star", "Six Point Star", "Honeycomb", "Circle Weave"]), c1 * 0.5, (cx, cy))
        lines += pl
    r_b = rin * R.uniform(0.45, 0.66)
    wf = R.uniform(0.65, 0.95)
    tipf = R.choice([1.0, 1.0, 0.4])
    for k in range(n):
        a = 2 * math.pi * k / n
        lines.append(petal(cx, cy, c1, r_b, a, (c1 + r_b) / 2 * math.pi / n * wf, tip=tipf))
    if R.random() < 0.7:
        for k in range(n):
            a = 2 * math.pi * (k + 0.5) / n
            lines.append(petal(cx, cy, c1 * 1.4, r_b * R.uniform(0.75, 0.9), a, (c1 + r_b) / 2 * math.pi / n * 0.45))
    lines.append(ring(cx, cy, r_b + web * 0.5))
    r_c = rin * R.uniform(0.78, 0.88)
    band = R.choice(["drops", "arches", "beads", "pattern", "double drops"])
    m = n * R.choice([1, 2, 2, 3])
    for k in range(m):
        a = 2 * math.pi * k / m
        if band == "drops":
            lines.append(petal(cx, cy, r_b + web * 2, r_c, a, (r_b + r_c) / 2 * math.pi / m * 0.75))
        elif band == "arches":
            lines.append(petal(cx, cy, r_b + web * 2, r_c, a, (r_b + r_c) / 2 * math.pi / m * 0.95, tip=0.3))
        elif band == "beads":
            rr = min((r_c - r_b) * 0.36, (r_b + r_c) / 2 * math.pi / m * 0.8)
            lines.append(ring(cx + (r_b + r_c) / 2 * math.cos(a), cy + (r_b + r_c) / 2 * math.sin(a), rr, 64))
        elif band == "double drops":
            mid = (r_b + r_c) / 2
            lines.append(petal(cx, cy, r_b + web * 1.5, mid, a, (r_b + mid) / 2 * math.pi / m * 0.7))
            lines.append(petal(cx, cy, mid + web, r_c, a, (mid + r_c) / 2 * math.pi / m * 0.7))
    if band == "pattern":
        ann = Point(cx, cy).buffer(r_c).difference(Point(cx, cy).buffer(r_b + web * 1.5))
        pl, _ = fill_band(R, ann, R.choice(ALL_FAMS[:5] + ["Honeycomb", "Trellis Rings"]), (r_c - r_b) * R.uniform(0.45, 0.7), (cx, cy))
        lines += pl
    lines.append(ring(cx, cy, r_c + web * 0.5))
    m2 = n * R.choice([2, 3, 4])
    outer = R.choice(["drops", "beads", "arches"])
    for k in range(m2):
        a = 2 * math.pi * (k + 0.5) / m2
        if outer == "beads":
            rr = min((rin - r_c) * 0.3, (r_c + rin) / 2 * math.pi / m2 * 0.7)
            lines.append(ring(cx + (r_c + rin) / 2 * math.cos(a), cy + (r_c + rin) / 2 * math.sin(a), rr, 40))
        else:
            lines.append(petal(cx, cy, r_c + web * 1.6, rin - web * 0.6, a, (r_c + rin) / 2 * math.pi / m2 * 0.7,
                               tip=0.3 if outer == "arches" else 1.0))
    holes = holes_from(region, lines, web, tool)
    st = f"{n}-fold, {band} band" + ({"round": "", "scalloped": ", scalloped", "pointed": ", pointed edge"}[edge])
    return dict(kind="Pro Mandala Jaali", style=st, w=D, h=D, outline=[outline], holes=holes,
                title=f"Mandala Jaali · {st} · Ø{D} mm")


# ------------------------------------------------------------------ border strip with any pattern family
def pro_border2(R, tool, web):
    if R.random() < 0.25:
        return pro.pro_border(R, tool, web)
    L = R.choice([600, 750, 900, 1000, 1200, 1500])
    Hh = R.choice([100, 120, 150, 180, 200, 250])
    edge = R.choice([15, 20, 25])
    web = max(web, R.choice([6.0, 6.5, 7.0, 8.0]))
    panel = box(0, 0, L, Hh)
    inner = box(edge, edge, L - edge, Hh - edge)
    ih = Hh - 2 * edge
    fam = R.choice(ALL_FAMS)
    k = R.choice([1, 1, 2])
    if fam in TILINGS or fam == "Twelve Point Rosette":
        a = ih / k / (2.4 if fam == "Eight Point Star" else 1.8)
    else:
        a = ih / k
    lines = [inner.exterior]
    pl, style = fill_band(R, inner, fam, a, (L / 2, Hh / 2))
    lines += pl
    holes = holes_from(inner, lines, web, tool)
    style = f"{style} band"
    return dict(kind="Pro Border Jaali", style=style, w=L, h=Hh, outline=[panel], holes=holes,
                title=f"Border Jaali · {style} · {L}×{Hh} mm")


# ------------------------------------------------------------------ corner bracket with more options
def pro_corner2(R, tool, web):
    S = R.choice([250, 300, 350, 400, 450, 500, 600])
    web = max(web, R.choice([6.0, 6.5, 7.0]))
    n = R.choice([3, 4, 5, 6, 7, 8])
    edge = R.choice(["round", "scalloped", "scalloped", "stepped"])
    pts = [(0, 0)]
    N = 240
    for k in range(N + 1):
        a = (math.pi / 2) * k / N
        if edge == "scalloped":
            rr = S - S * 0.035 * (1 - abs(math.cos(n * 2 * a)))
        elif edge == "stepped":
            rr = S - S * 0.05 * (1 - abs(math.cos(n * a)) ** 0.3)
        else:
            rr = S
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    shape = Polygon(pts)
    fr = R.choice([14, 16, 20])
    region = shape.buffer(-fr, join_style=1)
    rin = S - fr
    lines = [region.exterior]
    r1 = rin * R.uniform(0.15, 0.25)
    r2 = rin * R.uniform(0.55, 0.68)
    r3 = rin * R.uniform(0.8, 0.88)
    lines += [ring(0, 0, r1, 240), ring(0, 0, r2, 360), ring(0, 0, r3, 360)]
    q = math.pi / 2
    fan = R.choice(["blades", "blades", "pattern"])
    if fan == "blades":
        wf = R.uniform(0.3, 0.5)
        for k in range(n):
            a = q * (k + 0.5) / n
            lines.append(petal(0, 0, r1 + web, r2 - web * 0.5, a, (r1 + r2) / 2 * q / n * wf))
        for k in range(1, n):
            a = q * k / n
            lines.append(petal(0, 0, r1 + web * 3, r2 * 0.78, a, (r1 + r2) / 2 * q / n * 0.16))
    else:
        ann = Point(0, 0).buffer(r2).difference(Point(0, 0).buffer(r1)).intersection(box(0, 0, S, S))
        pl, _ = fill_band(R, ann, R.choice(ALL_FAMS[:5] + ["Honeycomb", "Circle Weave"]), (r2 - r1) * R.uniform(0.35, 0.55), (0, 0))
        lines += pl
    m = n * R.choice([1, 2, 3])
    band = R.choice(["beads", "drops", "arches"])
    for k in range(m):
        a = q * (k + 0.5) / m
        if band == "beads":
            rr = min((r3 - r2) * 0.3, (r2 + r3) / 2 * q / m * 0.7)
            lines.append(ring((r2 + r3) / 2 * math.cos(a), (r2 + r3) / 2 * math.sin(a), rr, 60))
        else:
            lines.append(petal(0, 0, r2 + web * 1.2, r3 - web * 0.6, a, (r2 + r3) / 2 * q / m * 0.38,
                               tip=0.3 if band == "arches" else 1.0))
    m2 = n * R.choice([2, 3, 4])
    for k in range(m2):
        a = q * (k + 0.5) / m2
        lines.append(petal(0, 0, r3 + web * 1.1, rin - web * 0.4, a, (r3 + rin) / 2 * q / m2 * 0.35))
    holes = holes_from(region, lines, web, tool)
    st = f"{n}-{'blade fan' if fan == 'blades' else 'part pattern fan'}, {band}" + ("" if edge == "round" else f", {edge}")
    return dict(kind="Pro Corner Bracket", style=st, w=S, h=S, outline=[shape], holes=holes,
                title=f"Corner Bracket Jaali · {st} · {S}×{S} mm")
