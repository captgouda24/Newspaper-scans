"""Gutter-aligned tiles from ALTO block coordinates vs the fixed overlapping grid of fetch_page_tiles.py.

python3 -I scripts/efficiency/gutter_tiles.py ALTO_PAGES.csv RESULTS_DIR OUT.csv
ALTO_PAGES.csv from fetch_alto.py (pages mode); RESULTS_DIR holds ads_page results (<task>/<page_id>/aNNN.json).
For each page: native size from IIIF info.json; the current grid (MAX_PX 2000, min_scale 0.8, 8% overlap); and
gutter tiles: column gutters = x ranges covered by no ALTO text block over >= 85% of the page height; adjacent
columns grouped while the tile stays <= 2500 native px wide; each strip cut at horizontal whitespace (no block
crossing) into pieces <= 2500 px tall (a forced cut if none). No overlap. Reports total tile pixels and the share
of the agent-found ads that lie wholly inside one tile (else they must be zoomed or stitched).
"""
import csv, glob, importlib.util, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("fpt", os.path.join(ROOT, "scripts/ads/fetch_page_tiles.py"))
fpt = importlib.util.module_from_spec(spec); spec.loader.exec_module(fpt)
sys.path.insert(0, os.path.join(ROOT, "scripts/embeddings"))
from alto_blocks import blocks  # noqa: E402
LIMIT = fpt.MAX_PX / 0.8
UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}


def inside(b, t, tol=0.003):
    return b[0] >= t[0] - tol and b[1] >= t[1] - tol and b[2] <= t[2] + tol and b[3] <= t[3] + tol


def gutter_tiles(bl, W, H):
    N = 1000
    cov = [0.0] * N
    for b in bl:
        for x in range(int(b["x0"] * N), min(N, int(b["x1"] * N) + 1)):
            cov[x] += b["y1"] - b["y0"]
    gut = [c < 0.15 for c in cov]
    cols, x, start = [], 0, None
    for i in range(N):
        if not gut[i] and start is None:
            start = i
        if gut[i] and start is not None:
            cols.append((start / N, i / N)); start = None
    if start is not None:
        cols.append((start / N, 1.0))
    cols = [c for c in cols if c[1] - c[0] > 0.02] or [(0.0, 1.0)]
    # extend to gutter midpoints so nothing is lost
    edges = [0.0] + [(cols[i][1] + cols[i + 1][0]) / 2 for i in range(len(cols) - 1)] + [1.0]
    strips, cur = [], [edges[0], edges[0]]
    for i in range(len(cols)):
        a, b = edges[i], edges[i + 1]
        if (b - cur[0]) * W <= LIMIT:
            cur[1] = b
        else:
            strips.append(tuple(cur)); cur = [a, b]
    strips.append(tuple(cur))
    tiles = []
    for x0, x1 in strips:
        sb = [b for b in bl if b["x1"] > x0 and b["x0"] < x1]
        y = 0.0
        while y < 1.0:
            ymax = min(1.0, y + LIMIT / H)
            if ymax >= 1.0:
                tiles.append((x0, y, x1, 1.0)); break
            # last horizontal whitespace before ymax
            cut = None
            for c in [k / 500 for k in range(int(ymax * 500), int((y + 0.3 * (ymax - y)) * 500), -1)]:
                if not any(b["y0"] < c < b["y1"] for b in sb):
                    cut = c; break
            cut = cut or ymax
            tiles.append((x0, y, x1, cut)); y = cut
    return tiles


def main():
    src, res, out = sys.argv[1:4]
    ads = {}
    for f in glob.glob(os.path.join(res, "*", "*", "a*.json")):
        d = json.load(open(f)); ads.setdefault(d["page_id"], []).append(d["bbox"])
    rows = []
    for p in csv.DictReader(open(src)):
        pid = p["page_id"]
        if not os.path.exists(p["path"]):
            continue
        t = open(p["path"]).read()
        m = re.search(r'service/ndnp/(\w+)/batch_([^/]+)/data/([^/]+)/([^/]+)/(\d+)/(\d+)', t) or None
        # IIIF info for native size: build the image service id from the ALTO file location
        info_cache = p["path"] + ".info.json"
        if not os.path.exists(info_cache):
            rows_src = [r for r in csv.DictReader(open(os.path.join(os.path.dirname(src), "..", "done_pages.csv"))) if r["page_id"] == pid]
            if not rows_src:
                continue
            r = rows_src[0]
            aw = re.search(r"_(\w{3})_", r["batch"])
            awardee = r["batch"].split("_")[0]
            svc = f"https://tile.loc.gov/image-services/iiif/service:ndnp:{awardee}:batch_{r['batch']}:data:{r['lccn']}:{r['reel']}:{r['dateed']}:{int(r['seq']):04d}/info.json"
            try:
                b = urllib.request.urlopen(urllib.request.Request(svc, headers=UA), timeout=60).read()
                open(info_cache, "wb").write(b); time.sleep(0.5)
            except Exception as e:
                print(pid, "info failed", e); continue
        info = json.load(open(info_cache)); W, H = info["width"], info["height"]
        bl = blocks(p["path"])
        nc, nr = fpt.n_tiles(W, LIMIT), fpt.n_tiles(H, LIMIT)
        xs, _ = fpt.spans(nc); ys, _ = fpt.spans(nr)
        grid = [(xs[c][0], ys[r][0], xs[c][1], ys[r][1]) for r in range(nr) for c in range(nc)]
        gt = gutter_tiles(bl, W, H)
        px = lambda T: sum((t[2] - t[0]) * W * (t[3] - t[1]) * H for t in T)
        A = ads.get(pid, [])
        rows.append({"page_id": pid, "W": W, "H": H, "grid_tiles": len(grid), "grid_px": int(px(grid)),
                     "gutter_tiles": len(gt), "gutter_px": int(px(gt)), "n_ads": len(A),
                     "ads_whole_grid": sum(any(inside(a, t) for t in grid) for a in A),
                     "ads_whole_gutter": sum(any(inside(a, t) for t in gt) for a in A)})
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    s = lambda k: sum(r[k] for r in rows)
    print(f"pages {len(rows)}; tiles per page: grid {s('grid_tiles')/len(rows):.1f}, gutter {s('gutter_tiles')/len(rows):.1f}; "
          f"pixels: gutter/grid = {s('gutter_px')/s('grid_px'):.2f}; ads wholly in one tile: grid {s('ads_whole_grid')}/{s('n_ads')}, "
          f"gutter {s('ads_whole_gutter')}/{s('n_ads')}")


if __name__ == "__main__":
    main()
