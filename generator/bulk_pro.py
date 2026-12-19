"""Overnight bulk build of pro designs into the library format (designs/library + library.json).
Usage: python3 bulk_pro.py --plan plan.json --start N --out REPO [--limit K]"""
import argparse, json, math, os, random, sys, tempfile, zipfile, io
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(__file__))
import ezdxf
from PIL import Image
from shapely.geometry import Polygon
from shapely.strtree import STRtree
import generate as G
import pro
import pro_extra as X
import pro_more as M

FUNCS = {
    "pattern": lambda R: pro.pro_pattern(R, 6.0, 7.0),
    "panel": lambda R: pro.pro_panel(R, 6.0, 7.0),
    "medallion": lambda R: pro.pro_medallion_panel(R, 6.0, 7.0),
    "mandala": lambda R: (pro.pro_mandala if R.random() < 0.15 else M.pro_mandala2)(R, 6.0, 7.0),
    "border": lambda R: M.pro_border2(R, 6.0, 7.0),
    "corner": lambda R: (pro.pro_corner if R.random() < 0.15 else M.pro_corner2)(R, 6.0, 7.0),
    "phone": lambda R: pro.fp_phone_stand(R, 6.0, 7.0),
    "furniture": lambda R: R.choice([
        lambda: pro.fp_stool(R, 6.0, 7.0), lambda: pro.fp_stool(R, 6.0, 7.0, table=True), lambda: pro.fp_shelf(R, 6.0, 7.0),
        lambda: X.fp_chair(R, 6.0, 7.0), lambda: X.fp_bench(R, 6.0, 7.0), lambda: X.fp_bench(R, 6.0, 7.0, True),
        lambda: X.fp_coffee_table(R, 6.0, 7.0), lambda: X.finger_box(R, 6.0, 7.0), lambda: X.fp_plant_stand(R, 6.0, 7.0)])(),
    "parametric": lambda R: R.choice([X.param_ripple_panel, X.param_voronoi, X.param_voronoi, X.param_sliced, X.param_waffle,
                                      X.param_slot_lamp, X.param_slat_shelf])(R, 6.0, 7.0),
    "mirror": lambda R: X.mirror_frame(R, 6.0, 7.0),
    "sofa": lambda R: R.choice([X.sofa_side, X.sofa_side, X.sofa_back, X.sofa_back, X.sofa_legs, X.sofa_kit])(R, 6.0, 7.0),
    "bed": lambda R: R.choice([lambda: X.bed_headboard(R, 6.0, 7.0), lambda: X.bed_headboard(R, 6.0, 7.0),
                               lambda: X.bed_headboard(R, 6.0, 7.0, "Footboard"), lambda: X.bed_kit(R, 6.0, 7.0)])(),
}
CAT_NAME = {"pattern": "Seamless Patterns", "panel": "Jaali Panels", "medallion": "Jaali Panels with Medallion",
            "mandala": "Mandala Jaali", "border": "Border Jaali", "corner": "Corner Brackets", "phone": "Mobile Stands",
            "furniture": "Flat-pack Furniture", "parametric": "Parametric Designs", "mirror": "Mirror Frames",
            "sofa": "Sofa Designs", "bed": "Bed Designs"}
JAALI = {"pattern", "panel", "medallion", "mandala", "border", "corner", "mirror"}

README = """CNC Edist design: {title}
Units: millimetres. Layers: OUTLINE = outer cut, JAALI_CUT = inside cuts{extra}.
Joints: slots are sheet thickness + 0.3 mm clearance, with dog-bone corners for the router bit.
Check your sheet's real thickness and scale slot widths if needed. Free to use.
"""


def valid(d, cat):
    if not d["outline"]:
        return False
    for p in d["outline"] + d["holes"]:
        if p.is_empty or not p.is_valid or p.area < 1:
            return False
    if cat in JAALI:
        area = sum(o.area for o in d["outline"])
        if not d["holes"] or (cat != "mirror" and max(h.area for h in d["holes"]) > 0.2 * area):
            return False
        if len(d["outline"]) > 1:
            return False
        tree = STRtree(d["holes"])
        for i, h in enumerate(d["holes"]):
            for j in tree.query(h, predicate="contains_properly"):
                if j != i:
                    return False
        ratio = sum(h.area for h in d["holes"]) / area
        if len(d["holes"]) < 8 or not (0.15 < ratio < 0.75):
            return False
    return True


def dhash(d):
    G.write_png(d, "/tmp/_dh_%d.png" % os.getpid(), size=80)
    im = Image.open("/tmp/_dh_%d.png" % os.getpid()).convert("L").resize((17, 16))
    px = list(im.tobytes())
    bits = 0
    for y in range(16):
        for x in range(16):
            bits = (bits << 1) | (px[y * 17 + x] > px[y * 17 + x + 1])
    return f"{bits:064x}"


def make_one(args):
    cat, seed = args
    R = random.Random(f"ovn-{cat}-{seed}")
    for _ in range(4):
        try:
            d = FUNCS[cat](R)
        except Exception as e:
            continue
        simp = lambda p: Polygon(p.exterior).simplify(0.15, preserve_topology=True)
        d["outline"] = [simp(p) for p in d["outline"]]
        d["holes"] = [simp(p) for p in d["holes"]]
        if d.get("extra"):
            d["extra"] = {k: [simp(p) for p in v] for k, v in d["extra"].items()}
        if valid(d, cat):
            d["kind"] = d["kind"].replace("Pro ", "")
            return cat, seed, d, dhash(d)
    return cat, seed, None, None


def write_dxf_x(d, path):
    # Light DXF: R2010, no extra linetypes/styles, coords rounded to 0.01 mm
    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = 4
    doc.layers.add("OUTLINE", color=1)
    doc.layers.add("JAALI_CUT", color=5)
    msp = doc.modelspace()
    for layer, pts in G.rings_of(d):
        msp.add_lwpolyline([(round(x, 2), round(y, 2)) for x, y in pts[:-1]], close=True, dxfattribs={"layer": layer})
    for layer, polys in (d.get("extra") or {}).items():
        doc.layers.add(layer, color=3)
        for p in polys:
            msp.add_lwpolyline([(round(x, 2), round(y, 2)) for x, y in p.exterior.coords[:-1]], close=True, dxfattribs={"layer": layer})
    doc.saveas(path)


def write_files(item_d, n, repo):
    d = item_d
    slug = f"{n:05d}-{G.slugify(d['kind'] + '-' + d['style'])}"
    sub = os.path.join(repo, "designs", "library", f"{(n - 1) // 250 + 1:02d}")
    os.makedirs(sub, exist_ok=True)
    base = os.path.join(sub, slug)
    title_core = d["title"] if "·" in d["title"] else f"{d['kind']} · {d['style']}"
    with tempfile.TemporaryDirectory() as td:
        t = os.path.join(td, slug)
        write_dxf_x(d, t + ".dxf"); G.write_svg(d, t + ".svg"); G.write_ai(d, t + ".ai")
        with zipfile.ZipFile(base + ".zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for ext in ("dxf", "svg", "ai"):
                z.write(f"{t}.{ext}", f"{slug}.{ext}")
            extra = "".join(f", {k} = glass rebate pocket line" for k in d.get("extra", {}))
            z.writestr("README.txt", README.format(title=title_core, extra=extra))
    G.write_png(d, base + ".png")
    rel = os.path.relpath(base, repo).replace(os.sep, "/")
    return dict(id=f"lib-{n:05d}", no=n, title=f"#{n:05d} {title_core}", kind=d["kind"], style=d["style"],
                width_mm=round(d["w"]), height_mm=round(d["h"]), holes=len(d["holes"]), tool_mm=6.0, web_mm=7.0,
                key=f"pro|{d['kind']}|{d['style']}|{round(d['w'])}|{round(d['h'])}|{len(d['holes'])}",
                files={"zip": rel + ".zip", "png": rel + ".png"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--max-mb", type=float, default=1e9)
    ap.add_argument("--stall", type=int, default=15)
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    state = json.load(open(a.state)) if os.path.exists(a.state) else {"items": [], "hashes": [], "keys": [], "made": {}}
    lib = json.load(open(os.path.join(a.repo, "designs", "library.json")))
    keys = set(x["key"] for x in lib) | set(state["keys"])
    hashes = set(state["hashes"])
    n = a.start + len(state["items"])
    with Pool(4) as pool:
        for cat, want in plan.items():
            have = state["made"].get(cat, 0)
            seed = state.get("seed_" + cat, 0)
            stall = 0
            while have < want and stall < a.stall and state.get("bytes", 0) < a.max_mb * 1e6:
                before = have
                batch = [(cat, seed + i) for i in range(min(40, (want - have) * 2))]
                seed += len(batch)
                for c, s, d, h in pool.imap(make_one, batch):
                    if d is None or have >= want:
                        continue
                    key = f"pro|{d['kind']}|{d['style']}|{round(d['w'])}|{round(d['h'])}|{len(d['holes'])}"
                    if h in hashes or key in keys:
                        continue
                    item = write_files(d, n, a.repo)
                    item["category"] = CAT_NAME[cat]
                    state["bytes"] = state.get("bytes", 0) + sum(os.path.getsize(os.path.join(a.repo, f)) for f in item["files"].values())
                    state["items"].append(item)
                    hashes.add(h); keys.add(key)
                    state["hashes"].append(h); state["keys"].append(key)
                    n += 1; have += 1
                stall = stall + 1 if have - before < 3 else 0
                state["made"][cat] = have
                state["seed_" + cat] = seed
                json.dump(state, open(a.state, "w"))
                print(cat, have, "/", want, flush=True)


if __name__ == "__main__":
    main()
