"""Write a hand-check package: one crop per extracted edge (A and B marked at their gazetteer positions
projected through the georeference) plus an HTML/CSV sheet with the extracted attributes and empty
verdict columns. Usage: python scripts/maps/09_handcheck.py <image> <edges.csv> <outdir> [n_sample=all] [seed=1]"""
import sys, os, html, numpy as np, pandas as pd
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
img, ef, out = sys.argv[1:4]; n = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] != "all" else None
seed = int(sys.argv[5]) if len(sys.argv) > 5 else 1
E = pd.read_csv(ef).dropna(subset=["px_a", "px_b"]).reset_index(drop=True); E["edge_id"] = [f"e{i:03d}" for i in range(len(E))]
if n: E = E.sample(n=min(n, len(E)), random_state=seed)
im = Image.open(img).convert("RGB"); os.makedirs(f"{out}/img", exist_ok=True); rows = []
for _, e in E.iterrows():
    x0, x1 = sorted([e.px_a, e.px_b]); y0, y1 = sorted([e.py_a, e.py_b]); pad = 110
    box = tuple(int(v) for v in (x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    c = im.crop(box); s = 2 if max(c.size) < 700 else 1; c = c.resize((c.width * s, c.height * s), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    for (px, py, lab) in ((e.px_a, e.py_a, "A"), (e.px_b, e.py_b, "B")):
        X, Y = (px - box[0]) * s, (py - box[1]) * s; r = 22 * s
        d.ellipse((X - r, Y - r, X + r, Y + r), outline=(220, 0, 0), width=3); d.text((X + r + 2, Y - r), lab, fill=(220, 0, 0))
    fn = f"img/{e.edge_id}.jpg"; c.save(f"{out}/{fn}", quality=88)
    rows.append(dict(edge_id=e.edge_id, town_a=e.town_a, town_b=e.town_b, miles=e.road_mi, surface=e.surface,
                     confidence=e.confidence, detour=e.detour, source_ref=e.source_ref, image=fn,
                     verdict_edge_exists="", verdict_miles_correct="", verdict_surface_correct="", reviewer_note=""))
R = pd.DataFrame(rows).sort_values("edge_id"); R.to_csv(f"{out}/handcheck.csv", index=False)
h = ["<!doctype html><meta charset=utf-8><title>Road edge hand-check</title><style>body{font:14px sans-serif;margin:16px}td{vertical-align:top;padding:6px;border-bottom:1px solid #ccc}img{max-width:560px}</style>",
     "<h1>Road edge hand-check</h1><p><small>Map crops: Clason, Mileage map of the best roads of Pennsylvania (1926), David Rumsey Map Collection List No. 13359.019, © Cartography Associates, CC BY-NC-SA 3.0; red circles added.</small></p><p>Red circles mark where the gazetteer places A and B (georeference error is about 1.5 km, so a circle can sit a little off the printed dot). For each row, check: is there a drawn road directly between A and B with no other named place on it? Is the printed mileage correct? Is the surface symbol correct? Record answers in handcheck.csv (y/n).</p><table>"]
for _, r in R.iterrows():
    h.append(f"<tr><td><img src='{r.image}'></td><td><b>{r.edge_id}</b><br>A = {html.escape(r.town_a)}<br>B = {html.escape(r.town_b)}<br>miles: {r.miles}<br>surface: {r.surface}<br>model confidence: {r.confidence}<br>printed/crow ratio: {r.detour}<br><small>{html.escape(r.source_ref)}</small></td></tr>")
open(f"{out}/index.html", "w").write("\n".join(h) + "</table>"); print(len(R), "edges written to", out)
