"""Shard runner for map / route-guide extraction (no paid APIs; the reading is done by the Claude Code
session that runs the shard).
  python scripts/maps/run_shard.py prepare <shard_id>   # fetch inputs into work/maps/shard_inputs/<id>/ and print the job
  python scripts/maps/run_shard.py finish  <shard_id> <your name>   # validate output JSON, mark done in work/map_shards.csv
Then commit and push (see work/README_shards.md)."""
import sys, os, re, json, datetime, urllib.request
import pandas as pd
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
M = pd.read_csv("work/map_shards.csv", dtype=str); cmd, sid = sys.argv[1], sys.argv[2]
row = M[M.shard_id == sid].iloc[0]; d = f"work/maps/shard_inputs/{sid}"
def fetch(url, fn, tries=6):
    import time
    for k in range(tries):
        try:
            urllib.request.urlretrieve(url, fn + ".part"); os.replace(fn + ".part", fn); return
        except Exception as e:
            if k == tries - 1: raise
            time.sleep(5 * 2 ** k)
def hf_file(path):
    from huggingface_hub import hf_hub_download
    # the dataset is public: download anonymously (a dummy token would be rejected outside the owner's proxy)
    return hf_hub_download("captgouda24/newspaper-ads-data", path, repo_type="dataset", token=False)
if cmd == "prepare":
    os.makedirs(d, exist_ok=True); spec = row.input_spec; files = []
    if spec.startswith("hf:"):
        path, crop = re.match(r"hf:(\S+) crop (\S+)", spec).groups(); x0, y0, x1, y1 = map(int, crop.split(","))
        im = Image.open(hf_file(path)); c = im.crop((x0, y0, x1, y1))
        m = re.search(r"legend (\d+),(\d+),(\d+),(\d+)", spec)
        if m:
            fn = f"{d}/legend.jpg"; im.crop(tuple(map(int, m.groups()))).save(fn, quality=92); files.append(fn)
        m = re.search(r"classes=(\S+)", spec)
        if m: print("Surface/line classes for this map:", m.group(1).replace(",", ", "))
        # quadrants, upscaled 1.6x (the pilot read tiles this way)
        w, h = c.size; qs = {"a": (0, 0, w * 7 // 13, h * 56 // 100), "b": (w * 6 // 13, 0, w, h * 56 // 100),
                             "c": (0, h * 46 // 100, w * 7 // 13, h), "d": (w * 6 // 13, h * 46 // 100, w, h)}
        for k, b in qs.items():
            q = c.crop(b); q = q.resize((int(q.width * 1.6), int(q.height * 1.6)), Image.LANCZOS)
            fn = f"{d}/{row.unit}_{k}.jpg"; q.save(fn, quality=92); files.append(fn)
    elif "archive.org leaves" in spec:
        l0, l1 = map(int, re.search(r"leaves (\d+)-(\d+)", spec).groups())
        for l in range(l0, l1 + 1):
            fn = f"{d}/leaf{l:04d}.jpg"
            if not os.path.exists(fn):
                wd = re.search(r"width=(\d+)", spec); wd = wd.group(1) if wd else "1300"
                fetch(f"https://archive.org/download/{row.source_id}/page/n{l}_w{wd}.jpg", fn)
            files.append(fn)
    elif "archive.org page images" in spec:
        p0, p1 = map(int, re.search(r"printed pages (\d+)-(\d+)", spec).groups()); off = int(re.search(r"page \+ (\d+)", spec).group(1))
        for p in range(p0, p1 + 1):
            fn = f"{d}/p{p}.jpg"
            if not os.path.exists(fn):
                fetch(f"https://archive.org/download/{row.source_id}/page/n{p + off}_w1300.jpg", fn)
            files.append(fn)
    print(f"SHARD {sid} ({row.kind}, {row.unit})\nRead the prompt: {row.prompt}\nSchema: {row.schema}\nImages (read each with the Read tool):")
    print("\n".join("  " + f for f in files)); print(f"Write the output JSON to: {row.output}\nThen: python scripts/maps/run_shard.py finish {sid} <your name>")
elif cmd == "finish":
    J = json.load(open(row.output))
    n = len(J.get("edges", [])) or sum(max(len(r["places"]) - 1, 0) for r in J.get("routes", []))
    try:
        import jsonschema; jsonschema.validate(J, json.load(open(row.schema))); ok = "schema ok"
    except ImportError: ok = "schema not checked (pip install jsonschema)"
    except Exception as e: ok = f"SCHEMA ERROR: {e}"; print(ok); sys.exit(1)
    M.loc[M.shard_id == sid, ["status", "run_by", "run_date", "n_edges"]] = ["done", sys.argv[3], str(datetime.date.today()), str(n)]
    if len(sys.argv) > 4: M.loc[M.shard_id == sid, "usage_note"] = sys.argv[4]
    M.to_csv("work/map_shards.csv", index=False); print(ok, "-", n, "edges; manifest updated. Commit and push now.")
