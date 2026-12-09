"""Append one manifest row per national Clason 1926 tile (work/maps/georef/c26_<slug>_tiles.csv) to
work/map_shards.csv, skipping tiles already queued. PA tiles that overlap the pilot grid (clason1926_r*c*) by
more than half are skipped (already read).
Usage: python scripts/maps/27_queue_clason_shards.py"""
import glob, os, pandas as pd
OCR = os.environ.get("OCR_DIR", "work/maps/ocr")   # set OCR_DIR to the Clason OCR words folder
CLASSES = "concrete,paved,hard_surfaced,graveled,improved,other_thoroughfare"
def legend_box(slug):
    """Legend crop from the OCR words: cluster around 'Thoroughfares'/'Graveled'/'LEGEND', padded."""
    f = f"{OCR}/clason1926_{slug}_words.csv"
    if not os.path.exists(f): return None
    W = pd.read_csv(f, dtype={"text": str}); W = W[W.text.notna()]
    a = W[W.text.str.contains("Thoroughfare|THOROUGHFARE|Graveled|GRAVELED|LEGEND|Legend", regex=True)]
    if a.empty: return None
    c = a.iloc[0]; near = W[(abs(W.x0 - c.x0) < 900) & (abs(W.y0 - c.y0) < 500)]
    near = near[near.text.str.contains("Paved|PAVED|Hard|HARD|Gravel|GRAVEL|Improved|IMPROVED|Thorough|THOROUGH|LEGEND|Legend|Concrete|CONCRETE|Dirt|Earth", regex=True)]
    return (int(near.x0.min()) - 450, int(near.y0.min()) - 150, int(near.x1.max()) + 750, int(near.y1.max()) + 150)
M = pd.read_csv("work/map_shards.csv", dtype=str)
S = pd.read_csv("work/maps/clason1926_sheets.csv").set_index("slug")
pilot = pd.read_csv("work/maps/georef/clason1926_tiles.csv")
have = set(M.unit); nxt = int(pd.to_numeric(M.shard_id).max()) + 1; rows = []
def overlap(a, b):
    w = max(0, min(a.x1, b.x1) - max(a.x0, b.x0)); h = max(0, min(a.y1, b.y1) - max(a.y0, b.y0)); return w * h / 1.3e6
for f in sorted(glob.glob("work/maps/georef/c26_*_tiles.csv")):
    T = pd.read_csv(f)
    for t in T.itertuples():
        if t.tile_id in have: continue
        slug = t.map_id.replace("clason1926_", "")
        if slug == "pa" and any(overlap(t, p) > 0.5 for p in pilot.itertuples()): continue
        s = S.loc[slug]; lb = legend_box(slug)
        leg = f" legend {max(lb[0],0)},{max(lb[1],0)},{lb[2]},{lb[3]}" if lb else ""
        rows.append(dict(shard_id=str(nxt), model="claude-opus-5-5", status="todo", kind="map_tile_roads", source_id=t.map_id,
                         unit=t.tile_id, source_url="https://www.davidrumsey.com/luna/servlet/detail/" + s.rumsey_id,
                         input_spec=f"hf:{s.hf_path} crop {t.x0},{t.y0},{t.x1},{t.y1}{leg} classes={CLASSES}",
                         prompt="prompts/maps/map_tile_roads_v2.md", schema="prompts/maps/map_tile_roads_v2.schema.json",
                         output=f"work/maps/tiles/{t.tile_id}.json", year="1926"))
        nxt += 1
M = pd.concat([M, pd.DataFrame(rows)], ignore_index=True); M.to_csv("work/map_shards.csv", index=False)
print(len(rows), "rows queued; manifest now", len(M))
