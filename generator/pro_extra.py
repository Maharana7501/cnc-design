"""More CNC design families: mirror frames, beds, sofas, flat-pack furniture and parametric designs.
All shapes are closed paths; inside corners of joints carry dog-bones for the router bit."""
import math
import random

from shapely import affinity
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union, voronoi_diagram

import generate as G
from pro import (TILINGS, as_design, dogbone_rect, holes_from, pattern_lines, petal, ring, scallop)

C = 0.3  # joint clearance, mm


def _polys(g, min_area=0):
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type == "Polygon" and not p.is_empty and p.area > min_area:
            out.append(p)
    return out


def fill_pattern(region, R, tool, web, cell=None, name=None):
    """Holes for a star-jaali field clipped to region (region keeps a solid rim of web)."""
    name = name or R.choice(list(TILINGS))
    lo, hi = TILINGS[name][1]
    unit = TILINGS[name][0](1.0)[0][0]
    minx, miny, maxx, maxy = region.bounds
    cell = cell or R.choice([70, 85, 100, 120])
    size = cell / unit
    pl = pattern_lines(name, region.bounds, size, R.uniform(lo, hi), ((minx + maxx) / 2, (miny + maxy) / 2))
    clip = region.buffer(web)
    lines = [g for g in (l.intersection(clip) for l in pl) if not g.is_empty]
    lines += [b for b in getattr(region.boundary, "geoms", [region.boundary])]
    return holes_from(region, lines, web, tool), name


def fill_mandala(cx, cy, r, R, tool, web, n=None):
    n = n or R.choice([8, 12, 16])
    lines = [ring(cx, cy, r, 240)]
    c1 = r * 0.2
    lines += [ring(cx, cy, c1, 120), G.star(cx, cy, c1 * 0.85, c1 * 0.45, n // 2 if n > 8 else n, 0)]
    r_b = r * 0.62
    for k in range(n):
        a = 2 * math.pi * k / n
        lines.append(petal(cx, cy, c1, r_b, a, (c1 + r_b) / 2 * math.pi / n * 0.85))
    lines.append(ring(cx, cy, r_b + web * 0.5, 240))
    m = n * 2
    for k in range(m):
        a = 2 * math.pi * (k + 0.5) / m
        lines.append(petal(cx, cy, r_b + web * 1.8, r - web * 0.6, a, (r_b + r) / 2 * math.pi / m * 0.75))
    return holes_from(Point(cx, cy).buffer(r, quad_segs=64), lines, web, tool)


def tabbed_rect(w, h, tabs, t):
    """Rectangle w×h with tabs: list of (side, centre, width); side in L,R,B,T; tab sticks out by t."""
    p = box(0, 0, w, h)
    for side, c, tw in tabs:
        if side == "L":
            p = p.union(box(-t, c - tw / 2, 0, c + tw / 2))
        elif side == "R":
            p = p.union(box(w, c - tw / 2, w + t, c + tw / 2))
        elif side == "B":
            p = p.union(box(c - tw / 2, -t, c + tw / 2, 0))
        else:
            p = p.union(box(c - tw / 2, h, c + tw / 2, h + t))
    return p


def slot_from_edge(part, x0, x1, y_edge, depth, r, down=True):
    """Open slot of width x1-x0 cut from a horizontal edge at y_edge, depth deep, dog-boned at the bottom."""
    yb = y_edge - depth if down else y_edge + depth
    cut = unary_union([box(x0, min(y_edge, yb) - (1 if not down else 0), x1, max(y_edge, yb) + (1 if down else 0)),
                       Point(x0, yb).buffer(r, quad_segs=8), Point(x1, yb).buffer(r, quad_segs=8)])
    return part.difference(cut)


# ------------------------------------------------------------------ mirror frames
def mirror_frame(R, tool, web):
    shape = R.choice(["Round", "Oval", "Rectangle", "Arch", "Scalloped round"])
    web = max(web, 7.0)
    bw = R.choice([70, 85, 100])
    rim = 10
    if shape in ("Round", "Scalloped round"):
        D = R.choice([500, 600, 700, 800])
        cx = cy = D / 2
        outer = scallop(cx, cy, D / 2, R.choice([16, 20, 24]), D * 0.02) if shape == "Scalloped round" else Point(cx, cy).buffer(D / 2, quad_segs=64)
        glass = Point(cx, cy).buffer(D / 2 - bw + 10, quad_segs=64)
        opening = Point(cx, cy).buffer(D / 2 - bw, quad_segs=64)
        W = H = D
        band = outer.buffer(-rim).difference(opening.buffer(rim))
        # radial petal band
        r0, r1 = D / 2 - bw + rim, D / 2 - rim
        n = R.choice([16, 20, 24, 32])
        lines = [ring(cx, cy, r0, 240), ring(cx, cy, r1, 240)]
        mot = R.choice(["petals", "drops", "beads"])
        for k in range(n):
            a = 2 * math.pi * k / n
            if mot == "beads":
                lines.append(ring(cx + (r0 + r1) / 2 * math.cos(a), cy + (r0 + r1) / 2 * math.sin(a), (r1 - r0) * 0.3, 60))
                lines.append(petal(cx, cy, r0 + web, r1 - web * 0.5, a + math.pi / n, (r0 + r1) / 2 * math.pi / n * 0.3))
            elif mot == "drops":
                lines.append(petal(cx, cy, r0 + web * 0.5, r1 - web * 0.5, a, (r0 + r1) / 2 * math.pi / n * 0.7))
            else:
                lines.append(petal(cx, cy, r0, r1, a, (r0 + r1) / 2 * math.pi / n * 0.9, tip=0.4))
        holes = holes_from(band, lines, web, tool)
        style = f"{shape}, {mot} band"
    else:
        W, H = R.choice([(500, 700), (600, 900), (450, 750), (600, 1200), (700, 1000)])
        if shape == "Oval":
            outer = affinity.scale(Point(0, 0).buffer(1, quad_segs=96), W / 2, H / 2)
            outer = affinity.translate(outer, W / 2, H / 2)
            opening = affinity.translate(affinity.scale(Point(0, 0).buffer(1, quad_segs=96), W / 2 - bw, H / 2 - bw), W / 2, H / 2)
            glass = affinity.translate(affinity.scale(Point(0, 0).buffer(1, quad_segs=96), W / 2 - bw + 10, H / 2 - bw + 10), W / 2, H / 2)
        elif shape == "Arch":
            outer = unary_union([box(0, 0, W, H - W / 2), Point(W / 2, H - W / 2).buffer(W / 2, quad_segs=64)])
            opening = outer.buffer(-bw, join_style=1)
            glass = outer.buffer(-bw + 10, join_style=1)
        else:
            outer = box(0, 0, W, H).buffer(-20, join_style=1).buffer(20, join_style=1)
            opening = box(bw, bw, W - bw, H - bw)
            glass = box(bw - 10, bw - 10, W - bw + 10, H - bw + 10)
        band = outer.buffer(-rim).difference(opening.buffer(rim))
        holes, name = fill_pattern(band, R, tool, web, cell=R.choice([55, 65, 80]))
        style = f"{shape}, {name} band"
    holes = [h for h in holes if not h.intersects(opening.buffer(rim * 0.5))]
    holes.append(Polygon(opening.exterior))
    gx0, gy0, gx1, gy1 = glass.bounds
    d = dict(kind="Mirror Frame", style=style, w=W, h=H, outline=[Polygon(outer.exterior)], holes=holes,
             extra={"GLASS_REBATE_8MM_DEEP": [Polygon(glass.exterior)]},
             title=f"Mirror Frame · {style} · {W}×{H} mm, glass {gx1 - gx0:.0f}×{gy1 - gy0:.0f} mm")
    return d


# ------------------------------------------------------------------ beds
BED_SIZES = {"Single": (914, 1905), "Double": (1372, 1905), "Queen": (1524, 1981), "King": (1829, 1981)}


def _board(R, tool, web, W, H, leg_h, top, deco):
    """Head/foot board W×H standing on its own legs; returns outline, holes, style words."""
    legw = 70
    pts = [(0, 0), (legw, 0), (legw, leg_h * 0.6)]
    # arch between the legs
    for k in range(1, 40):
        x = legw + (W - 2 * legw) * k / 40
        pts.append((x, leg_h * 0.6 + leg_h * 0.4 * math.sin(math.pi * k / 40) ** 0.5))
    pts += [(W - legw, leg_h * 0.6), (W - legw, 0), (W, 0)]
    if top == "Arch":
        rise = min(W * 0.12, 180)
        pts += [(W, H - rise)]
        for k in range(1, 60):
            x = W - W * k / 60
            pts.append((x, H - rise + rise * math.sin(math.pi * k / 60)))
        pts += [(0, H - rise)]
    elif top == "Camel back":
        pts += [(W, H * 0.82)]
        for k in range(1, 80):
            u = k / 80
            x = W - W * u
            y = H * 0.82 + H * 0.18 * (math.sin(math.pi * u) ** 2) * (0.75 + 0.25 * math.cos(2 * math.pi * u * 3) ** 2)
            pts.append((x, y))
        pts += [(0, H * 0.82)]
    elif top == "Scalloped":
        n = 5
        pts += [(W, H - 60)]
        for k in range(1, n * 20):
            u = k / (n * 20)
            pts.append((W - W * u, H - 60 + 60 * abs(math.sin(math.pi * n * u)) ** 0.6))
        pts += [(0, H - 60)]
    else:
        pts += [(W, H), (0, H)]
    outline = Polygon(pts).buffer(-8, join_style=1).buffer(8, join_style=1)
    fr = 45
    field = outline.intersection(box(legw + fr, leg_h + fr, W - legw - fr, H)).buffer(-fr if top != "Flat" else 0, join_style=1)
    field = field.intersection(outline.buffer(-fr, join_style=1))
    holes = []
    if deco in ("Jaali", "Jaali + medallion"):
        holes, name = fill_pattern(field, R, tool, web, cell=R.choice([90, 110, 130]))
        if deco == "Jaali + medallion":
            c = field.centroid
            rr = min(field.bounds[3] - field.bounds[1], field.bounds[2] - field.bounds[0]) * 0.36
            disc = Point(c.x, c.y).buffer(rr + web, quad_segs=64)
            keep = []
            for h in holes:
                if not h.intersects(disc):
                    keep.append(h)
                else:
                    keep += [Polygon(g.exterior) for g in _polys(h.difference(disc).buffer(-tool / 2).buffer(tool / 2), tool * tool * 2.5)]
            holes = keep + fill_mandala(c.x, c.y, rr, R, tool, web)
        deco = f"{deco} ({name})"
    elif deco == "Mandala":
        c = field.centroid
        rr = min(field.bounds[3] - field.bounds[1], field.bounds[2] - field.bounds[0]) * 0.45
        holes = fill_mandala(c.x, c.y, rr, R, tool, web)
    else:  # vertical slats with pointed tops
        x0, y0, x1, y1 = field.bounds
        n = max(5, int((x1 - x0) / 70))
        st = (x1 - x0) / n
        for k in range(n):
            xc = x0 + st * (k + 0.5)
            s = box(xc - st * 0.28, y0, xc + st * 0.28, y1 - st * 0.6).union(
                Polygon([(xc - st * 0.28, y1 - st * 0.6), (xc, y1 - st * 0.1), (xc + st * 0.28, y1 - st * 0.6)]))
            s = s.intersection(field.buffer(-web * 0.5))
            holes += [Polygon(g.exterior) for g in _polys(s.buffer(-tool / 2).buffer(tool / 2), tool * tool * 2.5)]
    return outline, holes, deco


def bed_headboard(R, tool, web, which="Headboard"):
    size = R.choice(list(BED_SIZES))
    bw, bl = BED_SIZES[size]
    t = R.choice([18, 25])
    W = bw + 2 * 40
    H = R.choice([1000, 1100, 1200]) if which == "Headboard" else R.choice([620, 680, 740])
    leg_h = 300 if which == "Headboard" else 220
    top = R.choice(["Arch", "Camel back", "Scalloped", "Flat"])
    deco = R.choice(["Jaali", "Jaali + medallion", "Mandala", "Slats"]) if which == "Headboard" else R.choice(["Jaali", "Slats"])
    web = max(web, 8.0)
    outline, holes, deco = _board(R, tool, web, W, H, leg_h, top, deco)
    # rail mortises (two per side) for the side-rail tenons
    for x in (40 / 2, W - 40 / 2):
        for y in (leg_h * 0.35, leg_h * 0.75):
            holes.append(Polygon(dogbone_rect(x - (t + C) / 2, y - 30, x + (t + C) / 2, y + 30, tool / 2).exterior))
    style = f"{size} {bw}×{bl} mm bed, {top.lower()} top, {deco.lower()}"
    return dict(kind=f"Bed {which}", style=style, w=W, h=H, outline=[outline], holes=holes,
                title=f"Bed {which} · {style} · {W}×{H} mm")


def bed_kit(R, tool, web):
    """Flat-pack bed frame: 2 side rails, centre beam, cross slats, all slotted; boards sold separately."""
    size = R.choice(list(BED_SIZES))
    bw, bl = BED_SIZES[size]
    t = R.choice([18, 25])
    r = tool / 2
    rh = 160
    ns = 12 if bl < 1950 else 13
    slat_w = 90
    parts = []
    def rail(L):
        p = box(0, 0, L, rh)
        for x in (-t, L):
            p = p.union(box(x, rh * 0.15, x + t, rh * 0.85))
        # slat notches from the top
        for k in range(ns):
            xc = L * (k + 0.5) / ns
            p = slot_from_edge(p, xc - slat_w / 2 - C, xc + slat_w / 2 + C, rh, t + C, r)
        # decorative cut-outs between notches
        holes = []
        for k in range(ns - 1):
            xc = L * (k + 1) / ns
            holes.append(petal(xc - 40, rh * 0.45, 0, 80, 0, 18))
        return dict(shape=p, holes=[Polygon(h.coords) for h in holes])
    parts += [rail(bl), rail(bl)]
    # centre beam with half-lap slots from the top for the slats
    beam = box(0, 0, bl, rh)
    for k in range(ns):
        xc = bl * (k + 0.5) / ns
        beam = slot_from_edge(beam, xc - slat_w / 2 - C, xc + slat_w / 2 + C, rh, t + C, r)
    parts.append(dict(shape=beam))
    for _ in range(ns):
        parts.append(dict(shape=box(0, 0, bw, slat_w)))
    d = as_design(parts, "Bed Frame Kit", f"{size} {bw}×{bl} mm, {t} mm sheet", f"{ns} slats")
    return d


# ------------------------------------------------------------------ sofas
def sofa_side(R, tool, web):
    t = R.choice([18, 25])
    D = R.choice([780, 820, 860])
    Hh = R.choice([620, 660, 700])
    seat = 420
    style = R.choice(["Scroll arm", "Square arm", "Slope arm"])
    pts = [(0, 0), (60, 0), (60, 120), (D - 60, 120), (D - 60, 0), (D, 0)]
    if style == "Scroll arm":
        pts += [(D, Hh - 90)]
        for k in range(1, 40):
            a = math.pi * k / 40
            pts.append((D - 45 + 45 * math.cos(a) * 0 + 45 * math.sin(a) * 0, 0))
        pts = pts[:-39]
        cx, cy, rr = D - 70, Hh - 70, 70
        for k in range(0, 41):
            a = -math.pi / 2 + math.pi * 1.25 * k / 40
            pts.append((cx + rr * math.cos(a) + 0 * k, cy + rr * math.sin(a)))
        pts += [(70, Hh - 40), (0, Hh - 70)]
    elif style == "Slope arm":
        pts += [(D, Hh - 40), (D * 0.75, Hh), (40, Hh + 80), (0, Hh + 60)]
    else:
        pts += [(D, Hh), (0, Hh)]
    side = Polygon(pts).buffer(0).buffer(-10, join_style=1).buffer(10, join_style=1)
    region = side.buffer(-55, join_style=1).difference(box(-1, -1, D + 1, 370))
    holes, name = fill_pattern(region, R, tool, max(web, 8.0), cell=R.choice([70, 85, 100]))
    # rail mortises: front rail, back rail, seat support
    for (xc, yc, w_, h_) in ((150, 230, t + C, 90), (D - 150, 230, t + C, 90), (D / 2, 300, 120, t + C)):
        holes.append(Polygon(dogbone_rect(xc - w_ / 2, yc - h_ / 2, xc + w_ / 2, yc + h_ / 2, tool / 2).exterior))
    st = f"{style}, {name} jaali, {t} mm sheet"
    return dict(kind="Sofa Side Panel", style=st, w=D, h=round(side.bounds[3]), outline=[Polygon(side.exterior)],
                holes=holes, title=f"Sofa Side Panel · {st} · {D}×{round(side.bounds[3])} mm")


def sofa_back(R, tool, web):
    seats = R.choice([2, 3])
    W = {2: 1400, 3: 1900}[seats]
    H = R.choice([380, 420, 460])
    web = max(web, 8.0)
    top = R.choice(["Camel back", "Flat", "Arch"])
    pts = [(0, 0), (W, 0)]
    if top == "Camel back":
        pts += [(W, H * 0.8)] + [(W - W * k / 80, H * 0.8 + H * 0.2 * math.sin(math.pi * k / 80) ** 2) for k in range(1, 80)] + [(0, H * 0.8)]
    elif top == "Arch":
        pts += [(W, H * 0.85)] + [(W - W * k / 80, H * 0.85 + H * 0.15 * math.sin(math.pi * k / 80)) for k in range(1, 80)] + [(0, H * 0.85)]
    else:
        pts += [(W, H), (0, H)]
    out = Polygon(pts).buffer(-10, join_style=1).buffer(10, join_style=1)
    field = out.buffer(-40, join_style=1)
    holes, name = fill_pattern(field, R, tool, web, cell=R.choice([70, 90, 110]))
    st = f"{seats}-seater, {top.lower()} top, {name}"
    return dict(kind="Sofa Back Jaali Panel", style=st, w=W, h=round(out.bounds[3]), outline=[Polygon(out.exterior)],
                holes=holes, title=f"Sofa Back Jaali Panel · {st} · {W}×{round(out.bounds[3])} mm")


def leg_profile(R, h, w):
    """Flat decorative leg profile (bun, tapered, cabriole-like, bracket)."""
    kind = R.choice(["Tapered", "Bun", "Cabriole", "Bracket"])
    n = 60
    if kind == "Tapered":
        xs = [(w * 0.5 - (w * 0.5 - w * 0.22) * (k / n) ** 1.2) for k in range(n + 1)]
    elif kind == "Bun":
        xs = [w * (0.3 + 0.2 * math.sin(math.pi * k / n) ** 0.7) for k in range(n + 1)]
    elif kind == "Cabriole":
        xs = [w * (0.25 + 0.25 * math.sin(math.pi * (k / n) * 1.5 + 0.2) ** 2) for k in range(n + 1)]
    else:
        pts = [(0, h), (w, h), (w, h * 0.15)]
        for k in range(1, 30):
            a = math.pi / 2 * k / 30
            pts.append((w - w * 0.75 * math.sin(a), h * 0.15 * (1 - math.cos(a)) + 0))
        pts += [(0, 0)]
        return Polygon(pts), kind
    left = [(w / 2 - xs[k], h - h * k / n) for k in range(n + 1)]
    right = [(w / 2 + xs[k], h - h * k / n) for k in range(n + 1)][::-1]
    return Polygon(left + right).buffer(0), kind


def sofa_legs(R, tool, web):
    h = R.choice([120, 150, 180, 220])
    w = R.choice([60, 70, 80])
    leg, kind = leg_profile(R, h, w)
    parts = [dict(shape=leg) for _ in range(4)]
    d = as_design(parts, "Sofa Legs (set of 4)", f"{kind} leg", f"{h} mm high, {w} mm wide")
    return d


def sofa_kit(R, tool, web):
    seats = R.choice([2, 3])
    W = {2: 1300, 3: 1800}[seats]
    t = R.choice([18, 25])
    s = sofa_side(R, tool, web)
    side = dict(shape=s["outline"][0], holes=s["holes"])
    parts = [side, side]
    rail = tabbed_rect(W, 90, [("L", 45, 60), ("R", 45, 60)], t)
    parts += [dict(shape=rail), dict(shape=rail)]
    sup = tabbed_rect(W, 120, [("L", 60, 90), ("R", 60, 90)], t)
    parts.append(dict(shape=sup))
    d = as_design(parts, "Sofa Frame Kit", f"{seats}-seater, {t} mm sheet", f"{W} mm seat width")
    return d


# ------------------------------------------------------------------ more flat-pack furniture
def finger_box(R, tool, web):
    """Finger-jointed open box / planter / crate: front, back, 2 ends, bottom."""
    t = R.choice([12, 15, 18])
    L, W, H = R.choice([(300, 200, 150), (400, 250, 200), (450, 300, 250), (350, 350, 300), (500, 300, 200)])
    r = tool / 2
    fw = 3 * t  # target finger width

    def segs(a, b):
        n = max(3, int((b - a) / fw))
        n += (n + 1) % 2  # odd
        return [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n) for k in range(n)]

    def notch_x(p, x0, x1, y_edge, inward):  # notch on a horizontal edge
        y1 = y_edge + inward
        rect = box(x0, min(y_edge, y1), x1, max(y_edge, y1))
        yy = y1
        return p.difference(unary_union([rect, Point(x0, yy).buffer(r, quad_segs=8), Point(x1, yy).buffer(r, quad_segs=8)]))

    def notch_y(p, y0, y1, x_edge, inward):
        x1 = x_edge + inward
        rect = box(min(x_edge, x1), y0, max(x_edge, x1), y1)
        return p.difference(unary_union([rect, Point(x1, y0).buffer(r, quad_segs=8), Point(x1, y1).buffer(r, quad_segs=8)]))

    def corner(p, x, y, sx, sy):  # remove t×t corner, dogbone at the inner corner
        rect = box(min(x, x + sx * t), min(y, y + sy * t), max(x, x + sx * t), max(y, y + sy * t))
        return p.difference(unary_union([rect, Point(x + sx * t, y + sy * t).buffer(r, quad_segs=8)]))

    # front/back L×H: keep fingers 0,2,4 on vertical edges (y in [t, H]); notch odd ones. Bottom edge x in [t, L-t]: notch even.
    def front():
        p = box(0, 0, L, H)
        for k, (a, b) in enumerate(segs(t, H)):
            if k % 2:
                p = notch_y(p, a, b, 0, t)
                p = notch_y(p, a, b, L, -t)
        for k, (a, b) in enumerate(segs(t, L - t)):
            if k % 2 == 0:
                p = notch_x(p, a, b, 0, t)
        return p

    def end():
        p = box(0, 0, W, H)
        for k, (a, b) in enumerate(segs(t, H)):
            if k % 2 == 0:
                p = notch_y(p, a, b, 0, t)
                p = notch_y(p, a, b, W, -t)
        p = corner(p, 0, 0, 1, 1)
        p = corner(p, W, 0, -1, 1)
        for k, (a, b) in enumerate(segs(t, W - t)):
            if k % 2 == 0:
                p = notch_x(p, a, b, 0, t)
        return p

    def bottom():
        p = box(0, 0, L, W)
        for k, (a, b) in enumerate(segs(t, L - t)):
            if k % 2:
                p = notch_x(p, a, b, 0, t)
                p = notch_x(p, a, b, W, -t)
        for k, (a, b) in enumerate(segs(t, W - t)):
            if k % 2:
                p = notch_y(p, a, b, 0, t)
                p = notch_y(p, a, b, L, -t)
        for (x, y, sx, sy) in ((0, 0, 1, 1), (L, 0, -1, 1), (0, W, 1, -1), (L, W, -1, -1)):
            p = corner(p, x, y, sx, sy)
        return p
    handle = R.random() < 0.6
    fr, en = front(), end()
    eh = []
    if handle:
        hx = W / 2
        eh = [unary_union([box(hx - 45, H - 55, hx + 45, H - 30), Point(hx - 45, H - 42.5).buffer(12.5), Point(hx + 45, H - 42.5).buffer(12.5)])]
    parts = [dict(shape=fr), dict(shape=fr), dict(shape=en, holes=eh), dict(shape=en, holes=eh), dict(shape=bottom())]
    kind = R.choice(["Finger Joint Box", "Planter Box", "Storage Crate"])
    return as_design(parts, kind, f"{t} mm sheet, finger joints" + (", hand holes" if handle else ""), f"{L}×{W}×{H} mm")


def fp_chair(R, tool, web):
    t = R.choice([15, 18])
    r = tool / 2
    D, SH, BH, W = R.choice([420, 450]), 450, R.choice([820, 860, 900]), R.choice([400, 420, 450])
    lw = 50
    side = Polygon([(0, 0), (lw, 0), (lw, SH - 80), (D - lw - 10, SH - 80), (D - lw, 0), (D, 0), (D + 40, BH), (D + 40 - lw, BH),
                    (D - lw + 5, SH + 10), (D - lw - 5, SH), (0, SH)]).buffer(6, join_style=1).buffer(-6, join_style=1)
    holes = []
    # seat tabs (2) just under the seat line
    for xc in (D * 0.28, D * 0.66):
        holes.append(dogbone_rect(xc - 30 - C / 2, SH - 18 - t - C / 2, xc + 30 + C / 2, SH - 18 + C / 2, r))
    # back rest: two mortises along the back leg
    ang = math.atan2(BH - SH, 45)
    for f in (0.45, 0.8):
        yc = SH + (BH - SH) * f
        xc = D - lw / 2 + (yc - SH) * 45 / (BH - SH) - 2
        holes.append(affinity.translate(affinity.rotate(dogbone_rect(-(t + C) / 2, -35, (t + C) / 2, 35, r), ang - math.pi / 2, origin=(0, 0), use_radians=True), xc, yc))
    # stretcher
    holes.append(dogbone_rect(D / 2 - 35, 140, D / 2 + 35, 140 + t + C, r))
    side_p = dict(shape=side, holes=holes)
    seat = tabbed_rect(W, D - 10, [("L", D * 0.28, 60), ("R", D * 0.28, 60), ("L", D * 0.66, 60), ("R", D * 0.66, 60)], t)
    seat = seat.difference(box(-t - 1, -1, 0, 0))
    style = R.choice(["Slat back", "Jaali back", "Plain back"])
    bh = (BH - SH) * 0.55
    back = tabbed_rect(W, bh, [("L", bh * 0.18, 70), ("R", bh * 0.18, 70), ("L", bh * 0.82, 70), ("R", bh * 0.82, 70)], t)
    bholes = []
    if style == "Jaali back":
        bholes, nm = fill_pattern(box(30, 30, W - 30, bh - 30), R, tool, max(web, 7.0), cell=70)
        style = f"Jaali back ({nm})"
    elif style == "Slat back":
        n = 5
        for k in range(n):
            xc = 40 + (W - 80) * (k + 0.5) / n
            bholes.append(unary_union([box(xc - 12, 40, xc + 12, bh - 40), Point(xc, 40).buffer(12), Point(xc, bh - 40).buffer(12)]))
    stretch = tabbed_rect(W, 70, [("L", 35, 70), ("R", 35, 70)], t)
    parts = [side_p, side_p, dict(shape=seat), dict(shape=back, holes=bholes), dict(shape=stretch)]
    return as_design(parts, "Flat-pack Chair", f"{style}, {t} mm sheet", f"seat {SH} mm, back {BH} mm")


def fp_bench(R, tool, web, table=False):
    t = R.choice([18, 25])
    r = tool / 2
    if table:
        L, D, H = R.choice([(1200, 750), (1500, 800), (1800, 900)]) + (750,)
    else:
        L, D, H = R.choice([(900, 320), (1200, 350), (1500, 380)]) + (450,)
    legw = D - 40
    top_tabs = [legw * 0.25, legw * 0.75]
    tw = 60
    pts = [(0, 0), (legw, 0), (legw * 0.88, H - t), (legw * 0.12, H - t)]
    leg = Polygon(pts)
    for xc in top_tabs:
        leg = leg.union(box(xc - tw / 2, H - t - 1, xc + tw / 2, H))
    arch = affinity.translate(affinity.scale(Point(0, 0).buffer(1, quad_segs=48), legw * 0.3, H * 0.25), legw / 2, 0)
    leg = leg.difference(arch)
    sh = max(90, H * 0.14)
    st_y = H * 0.42
    mort = dogbone_rect(legw / 2 - (t + C) / 2, st_y - sh / 2 - C / 2, legw / 2 + (t + C) / 2, st_y + sh / 2 + C / 2, r)
    win = [petal(legw / 2, st_y + sh / 2 + 40, 0, H - t - 60 - st_y - sh / 2 - 40, math.pi / 2, legw * 0.1)]
    leg_p = dict(shape=leg, holes=[mort] + [Polygon(w.coords) for w in win])
    inset = 80
    top = box(0, 0, L, D).buffer(-15, join_style=1).buffer(15, join_style=1)
    th = []
    for x in (inset + t / 2, L - inset - t / 2):
        for yc in top_tabs:
            yy = 20 + yc
            th.append(dogbone_rect(x - (t + C) / 2, yy - (tw + C) / 2, x + (t + C) / 2, yy + (tw + C) / 2, r))
    # stretcher with through tenons and wedge holes
    SL = L - 2 * inset + 2 * 60
    stre = box(0, 0, SL, sh)
    stre = stre.difference(box(-1, -1, 60 - t / 2 - 2, sh * 0.2)).difference(box(-1, sh * 0.8, 60 - t / 2 - 2, sh + 1))
    stre = stre.difference(box(SL - 60 + t / 2 + 2, -1, SL + 1, sh * 0.2)).difference(box(SL - 60 + t / 2 + 2, sh * 0.8, SL + 1, sh + 1))
    wedge_h = [box(60 - t / 2 - 30, sh * 0.35, 60 - t / 2 - 14, sh * 0.65), box(SL - 60 + t / 2 + 14, sh * 0.35, SL - 60 + t / 2 + 30, sh * 0.65)]
    wedges = [Polygon([(0, 0), (16, 0), (10, sh * 0.6 + 40), (0, sh * 0.6 + 40)]) for _ in range(2)]
    parts = [leg_p, leg_p, dict(shape=top, holes=th), dict(shape=stre, holes=wedge_h)] + [dict(shape=w) for w in wedges]
    kind = "Trestle Dining Table" if table else "Flat-pack Bench"
    return as_design(parts, kind, f"wedged tenon, {t} mm sheet", f"{L}×{D}×{H} mm")


def fp_coffee_table(R, tool, web):
    t = R.choice([18, 25])
    r = tool / 2
    L, D, H = R.choice([(900, 500), (1000, 550), (1100, 600)]) + (R.choice([400, 450]),)
    endw = D - 40
    tw = 70
    shelf_y = 120
    end = box(0, 0, endw, H - t)
    for xc in (endw * 0.25, endw * 0.75):
        end = end.union(box(xc - tw / 2, H - t - 1, xc + tw / 2, H))
    end = end.difference(affinity.translate(affinity.scale(Point(0, 0).buffer(1, quad_segs=48), endw * 0.33, 70), endw / 2, 0))
    style = R.choice(["Jaali ends", "Plain ends", "Mandala ends"])
    eh = [dogbone_rect(endw * f - (tw + C) / 2, shelf_y, endw * f + (tw + C) / 2, shelf_y + t + C, r) for f in (0.25, 0.75)]
    region = box(45, shelf_y + t + 50, endw - 45, H - t - 45)
    if style == "Jaali ends":
        hh, nm = fill_pattern(region, R, tool, max(web, 7.0), cell=70)
        eh += hh
        style = f"Jaali ends ({nm})"
    elif style == "Mandala ends":
        c = region.centroid
        eh += fill_mandala(c.x, c.y, min(region.bounds[2] - region.bounds[0], region.bounds[3] - region.bounds[1]) * 0.48, R, tool, 6.5)
    top = box(0, 0, L, D).buffer(-25, join_style=1).buffer(25, join_style=1)
    th = []
    for x in (60 + t / 2, L - 60 - t / 2):
        for f in (0.25, 0.75):
            yy = 20 + endw * f
            th.append(dogbone_rect(x - (t + C) / 2, yy - (tw + C) / 2, x + (t + C) / 2, yy + (tw + C) / 2, r))
    SL = L - 120 - t
    shelf = tabbed_rect(SL, endw, [("L", endw * 0.25, tw), ("R", endw * 0.25, tw), ("L", endw * 0.75, tw), ("R", endw * 0.75, tw)], t)
    parts = [dict(shape=end, holes=eh), dict(shape=end, holes=eh), dict(shape=top, holes=th), dict(shape=shelf)]
    return as_design(parts, "Flat-pack Coffee Table", f"{style}, {t} mm sheet", f"{L}×{D}×{H} mm")


def fp_plant_stand(R, tool, web):
    t = R.choice([12, 15, 18])
    r = tool / 2
    H = R.choice([300, 450, 600])
    Dm = R.choice([220, 260, 300])
    h = H - t
    w = Dm
    leg = Polygon([(-w / 2, 0), (w / 2, 0), (w * 0.4, h), (-w * 0.4, h)])
    leg = leg.difference(affinity.scale(Point(0, 0).buffer(1, quad_segs=40), w * 0.3, h * 0.25, origin=(0, 0)))
    win = petal(0, h * 0.35, 0, h * 0.45, math.pi / 2, w * 0.12)
    hw = (t + C) / 2
    a = leg.difference(unary_union([box(-hw, h / 2, hw, h + 1), Point(-hw, h / 2).buffer(r), Point(hw, h / 2).buffer(r)]))
    b = leg.difference(unary_union([box(-hw, -1, hw, h / 2), Point(-hw, h / 2).buffer(r), Point(hw, h / 2).buffer(r)]))
    ring_top = Point(0, 0).buffer(Dm / 2 + 20, quad_segs=64).difference(Point(0, 0).buffer(Dm / 2 - 50, quad_segs=64))
    parts = [dict(shape=a, holes=[Polygon(win.coords)]), dict(shape=b, holes=[Polygon(win.coords)]), dict(shape=ring_top)]
    return as_design(parts, "Flat-pack Plant Stand", f"cross-slot, {t} mm sheet", f"H {H} mm, pot up to {Dm} mm")


# ------------------------------------------------------------------ parametric designs
def param_ripple_panel(R, tool, web):
    """Wall panel of parallel slots whose width swells along a wave (moiré / ripple look)."""
    W, H = R.choice([(600, 600), (600, 1200), (450, 900), (900, 600), (1200, 600)])
    web = max(web, 8.0)
    pitch = R.choice([36, 44, 52, 60])
    gmin, gmax = tool + 1.5, pitch - web
    mode = R.choice(["Wave", "Ripple", "Diagonal wave", "Double wave"])
    fr = 35
    holes = []
    rows = int((H - 2 * fr) / pitch)
    y0 = (H - rows * pitch) / 2
    kx, ky = 2 * math.pi / W * R.choice([1, 1.5, 2]), 2 * math.pi / H * R.choice([1, 1.5, 2])
    def g(x, y):
        if mode == "Ripple":
            rr = math.hypot(x - W / 2, y - H / 2)
            v = 0.5 + 0.5 * math.cos(rr / max(W, H) * 2 * math.pi * 2.5)
        elif mode == "Diagonal wave":
            v = 0.5 + 0.5 * math.sin((x + y) * kx)
        elif mode == "Double wave":
            v = 0.5 + 0.25 * math.sin(x * kx) + 0.25 * math.cos(y * ky * 2)
        else:
            v = 0.5 + 0.5 * math.sin(x * kx + math.sin(y * ky) * 1.2)
        return gmin + (gmax - gmin) * v
    xs = [fr + (W - 2 * fr) * i / 120 for i in range(121)]
    for k in range(rows):
        yc = y0 + pitch * (k + 0.5)
        top = [(x, yc + g(x, yc) / 2) for x in xs]
        bot = [(x, yc - g(x, yc) / 2) for x in xs[::-1]]
        p = Polygon(top + bot).buffer(-tool / 2 + 0.01).buffer(tool / 2)
        holes += [Polygon(q.exterior).simplify(0.05) for q in _polys(p, tool * tool * 2)]
    return dict(kind="Parametric Wall Panel", style=f"{mode} slots", w=W, h=H, outline=[box(0, 0, W, H)], holes=holes,
                title=f"Parametric Wall Panel · {mode} slots · {W}×{H} mm")


def param_voronoi(R, tool, web):
    W, H = R.choice([(600, 600), (600, 900), (450, 900), (900, 600), (600, 1200)])
    web = max(web, 8.0)
    fr = 35
    n = R.choice([40, 60, 90, 130])
    mode = R.choice(["Even", "Dense centre", "Gradient"])
    pts = []
    tries = 0
    mind = math.sqrt((W - 2 * fr) * (H - 2 * fr) / n) * 0.6
    while len(pts) < n and tries < n * 60:
        tries += 1
        x, y = R.uniform(-40, W + 40), R.uniform(-40, H + 40)
        if mode == "Dense centre":
            x = W / 2 + (x - W / 2) * R.random() ** 0.4
            y = H / 2 + (y - H / 2) * R.random() ** 0.4
        elif mode == "Gradient":
            y = H * (R.random() ** 1.8)
        md = mind * (0.6 if mode != "Even" else 1.0)
        if all(math.hypot(x - a, y - b) > md for a, b in pts):
            pts.append((x, y))
    cells = voronoi_diagram(MultiPoint(pts), envelope=box(-200, -200, W + 200, H + 200))
    field = box(fr, fr, W - fr, H - fr)
    holes = []
    rr = R.choice([6, 10, 16])
    for c in cells.geoms:
        q = c.intersection(field).buffer(-web / 2 - rr, join_style=2).buffer(rr, quad_segs=12)
        for p in _polys(q, tool * tool * 4):
            p = p.buffer(-tool / 2).buffer(tool / 2)
            holes += [Polygon(g_.exterior).simplify(0.05) for g_ in _polys(p, tool * tool * 4)]
    return dict(kind="Parametric Voronoi Panel", style=f"{mode}, {len(pts)} cells", w=W, h=H, outline=[box(0, 0, W, H)],
                holes=holes, title=f"Parametric Voronoi Panel · {mode}, {len(pts)} cells · {W}×{H} mm")


def param_sliced(R, tool, web):
    """Stacked-layer bowl / vase / lamp: each sheet layer is a ring; alignment dowel holes through all."""
    t = R.choice([12, 15, 18])
    kind = R.choice(["Bowl", "Vase", "Pen Holder", "Tealight Holder"])
    sides = R.choice([0, 6, 8, 12])
    twist = R.choice([0, 3, 5, 8]) if sides else 0
    Hh = {"Bowl": R.choice([90, 120, 150]), "Vase": R.choice([180, 240, 300]), "Pen Holder": 108, "Tealight Holder": 54}[kind]
    n = max(3, round(Hh / t))
    Rm = {"Bowl": R.choice([110, 130, 150]), "Vase": R.choice([70, 85, 100]), "Pen Holder": 50, "Tealight Holder": 55}[kind]
    wall = R.choice([14, 18])
    parts = []
    for k in range(n):
        z = (k + 0.5) / n
        if kind == "Bowl":
            ro = Rm * (0.45 + 0.55 * math.sqrt(z))
        elif kind == "Vase":
            ro = Rm * (0.75 + 0.35 * math.sin(math.pi * z * 1.1) - 0.25 * z)
        else:
            ro = Rm * (1 - 0.08 * z)
        if sides:
            shp = Polygon([(ro * math.cos(2 * math.pi * j / sides + math.radians(twist * k)), ro * math.sin(2 * math.pi * j / sides + math.radians(twist * k))) for j in range(sides)])
            shp = shp.buffer(-4, join_style=1).buffer(4, join_style=1)
        else:
            shp = Point(0, 0).buffer(ro, quad_segs=48)
        holes = []
        if k > 0 or kind in ("Pen Holder",):
            inner = shp.buffer(-wall, join_style=1)
            if kind == "Tealight Holder" and k == n - 1:
                inner = Point(0, 0).buffer(20, quad_segs=32)
            if k > 0:
                holes.append(Polygon(inner.exterior))
        dr = (min(ro for ro in [Rm * 0.45]) if kind == "Bowl" else Rm * 0.6) * 0.75
        if k == 0:
            dr = min(dr, ro - wall / 2)
        ring_r = (shp.buffer(-wall / 2).exterior.distance(Point(0, 0)) if k > 0 else dr)
        for j in range(3):
            a = 2 * math.pi * j / 3 + 0.3
            rr_ = ring_r if k > 0 else dr
            holes.append(Point(rr_ * math.cos(a), rr_ * math.sin(a)).buffer(3.1, quad_segs=12))
        parts.append(dict(shape=shp, holes=holes))
    style = f"{'round' if not sides else str(sides) + '-sided'}{', twist ' + str(twist) + '° per layer' if twist else ''}, {n} layers of {t} mm"
    return as_design(parts, f"Parametric Stacked {kind}", style, f"H {n * t} mm, 6 mm dowels")


def param_waffle(R, tool, web):
    """Interlocking waffle grid: ribs in X slotted from the top, ribs in Y slotted from the bottom."""
    t = R.choice([9, 12, 15, 18])
    r = tool / 2
    what = R.choice(["Wave stool", "Dome", "Ripple wall art", "Wave bench"])
    if what == "Wave bench":
        Lx, Ly, nx, ny, base, amp = 1000, 380, 7, 3, 380, 60
    elif what == "Wave stool":
        Lx, Ly, nx, ny, base, amp = 380, 380, 4, 4, 400, 40
    elif what == "Dome":
        Lx, Ly, nx, ny, base, amp = 500, 500, 6, 6, 60, 200
    else:
        Lx, Ly, nx, ny, base, amp = 600, 600, 7, 7, 40, 60
    ph = R.uniform(0, 6.28)
    def z(x, y):
        if what == "Dome":
            u, v = (x / Lx - 0.5) * 2, (y / Ly - 0.5) * 2
            return base + amp * max(0.0, 1 - (u * u + v * v) / 2) ** 0.7
        if what == "Ripple wall art":
            rr = math.hypot(x - Lx / 2, y - Ly / 2)
            return base + amp * (0.5 + 0.5 * math.cos(rr / 60 + ph))
        return base + amp * (0.5 + 0.5 * math.sin(x / Lx * 2 * math.pi * 1.5 + ph) * math.cos(y / Ly * math.pi))
    xs = [Lx * (i + 0.5) / nx for i in range(nx)]
    ys = [Ly * (j + 0.5) / ny for j in range(ny)]
    parts = []
    N = 80
    for y in ys:  # X ribs: profile along x, slots from the top at each x crossing
        top = [(Lx * i / N, z(Lx * i / N, y)) for i in range(N + 1)]
        p = Polygon([(0, 0)] + top + [(Lx, 0)])
        for x in xs:
            h = z(x, y)
            p = p.difference(unary_union([box(x - (t + C) / 2, h / 2, x + (t + C) / 2, h + 50),
                                          Point(x - (t + C) / 2, h / 2).buffer(r), Point(x + (t + C) / 2, h / 2).buffer(r)]))
        parts.append(dict(shape=p))
    for x in xs:  # Y ribs: slots from the bottom
        top = [(Ly * j / N, z(x, Ly * j / N)) for j in range(N + 1)]
        p = Polygon([(0, 0)] + top + [(Ly, 0)])
        for y in ys:
            h = z(x, y)
            p = p.difference(unary_union([box(y - (t + C) / 2, -50, y + (t + C) / 2, h / 2),
                                          Point(y - (t + C) / 2, h / 2).buffer(r), Point(y + (t + C) / 2, h / 2).buffer(r)]))
        parts.append(dict(shape=p))
    return as_design(parts, "Parametric Waffle", f"{what}, {nx}×{ny} ribs, {t} mm sheet", f"{Lx}×{Ly} mm")


def param_slot_lamp(R, tool, web):
    """Radial rib lamp: N ribs locked into a top and a bottom ring by half slots."""
    t = R.choice([6, 9, 12])
    r = min(tool, 3.175) / 2
    n = R.choice([8, 10, 12, 16])
    H = R.choice([280, 340, 400])
    rin = 45  # bulb space
    shape = R.choice(["Globe", "Vase", "Cone", "Wave"])
    def ro(zf):
        if shape == "Globe":
            return rin + 30 + 80 * math.sin(math.pi * zf)
        if shape == "Vase":
            return rin + 25 + 60 * math.sin(math.pi * zf * 1.2) ** 2
        if shape == "Cone":
            return rin + 20 + 90 * (1 - zf)
        return rin + 40 + 25 * math.sin(zf * 4 * math.pi)
    band = 36
    zb, zt = 20, H - 20 - t
    pts = [(0, 0)] + [(ro(k / 60) - rin, H * k / 60) for k in range(61)] + [(0, H)]
    rib = Polygon(pts).buffer(0)
    for zz in (zb, zt):
        rib = rib.difference(unary_union([box(-1, zz - C / 2, band / 2, zz + t + C / 2),
                                          Point(band / 2, zz - C / 2).buffer(r), Point(band / 2, zz + t + C / 2).buffer(r)]))
    ring_ = Point(0, 0).buffer(rin + band, quad_segs=64).difference(Point(0, 0).buffer(rin, quad_segs=64))
    for k in range(n):
        a = 2 * math.pi * k / n
        sl = box(rin + band / 2, -(t + C) / 2, rin + band + 5, (t + C) / 2)
        sl = unary_union([sl, Point(rin + band / 2, -(t + C) / 2).buffer(r), Point(rin + band / 2, (t + C) / 2).buffer(r)])
        ring_ = ring_.difference(affinity.rotate(sl, a, origin=(0, 0), use_radians=True))
    win = petal(10, H * 0.25, 0, H * 0.5, math.pi / 2, 6)
    parts = [dict(shape=rib, holes=[]) for _ in range(n)] + [dict(shape=ring_), dict(shape=ring_)]
    return as_design(parts, "Parametric Slot Lamp", f"{shape}, {n} ribs, {t} mm sheet", f"H {H} mm, Ø{round(2 * (rin + 120))} mm max")


def param_slat_shelf(R, tool, web):
    """Wave wall shelf: wavy side ribs joined by straight shelves with tabs."""
    t = R.choice([12, 15, 18])
    r = tool / 2
    H, D, L = R.choice([600, 800, 1000]), R.choice([200, 230, 260]), R.choice([500, 700, 900])
    nsh = 3 if H < 800 else 4
    ys = [40 + (H - 80) * k / (nsh - 1) for k in range(nsh)]
    amp = R.choice([20, 30, 40])
    waves = R.choice([1, 1.5, 2])
    pts = [(0, 0)] + [(D + amp * math.sin(2 * math.pi * waves * k / 80), H * k / 80) for k in range(81)] + [(0, H)]
    side = Polygon(pts).buffer(0)
    sh_d = D - amp - 10
    holes = []
    for y in ys:
        for f in (0.25, 0.7):
            xc = sh_d * f
            holes.append(dogbone_rect(xc - 25 - C / 2, y - (t + C) / 2, xc + 25 + C / 2, y + (t + C) / 2, r))
    shelf = tabbed_rect(L, sh_d, [("L", sh_d * 0.25, 50), ("R", sh_d * 0.25, 50), ("L", sh_d * 0.7, 50), ("R", sh_d * 0.7, 50)], t)
    parts = [dict(shape=side, holes=holes), dict(shape=side, holes=holes)] + [dict(shape=shelf) for _ in ys]
    return as_design(parts, "Parametric Wave Shelf", f"{nsh} shelves, {t} mm sheet", f"{L}×{H}×{round(sh_d)} mm")
