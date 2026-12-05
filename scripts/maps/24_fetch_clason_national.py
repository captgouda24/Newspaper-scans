"""Fetch every state sheet of Clason's Touring Atlas of the United States (1926), David Rumsey Map
Collection pub list 13359.000 (CC BY-NC-SA), stitch from IIIF, and upload to the HF dataset under
maps/scans/clason1926/. Writes work/maps/clason1926_sheets.csv (slug, rumsey id, title, size, sha).
Usage: python scripts/maps/24_fetch_clason_national.py QUERY_JSON OUTDIR"""
import sys, json, re, os, hashlib, subprocess, csv
from huggingface_hub import HfApi
q, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
api = HfApi(token="dummy")
rows = []
done = {r["slug"]: r for r in csv.DictReader(open("work/maps/clason1926_sheets.csv"))} if os.path.exists("work/maps/clason1926_sheets.csv") else {}
for r in json.load(open(q)):
    t = r["title"]
    m = re.search(r"best roads of (.+?)[\.:]", t) or re.search(r"map : (\w[\w ]+)\.", t)
    if not m: continue
    name = m.group(1).replace(" and ", "_").replace(",", "")
    slug = re.sub(r"[^a-z_]+", "", name.lower().replace(" ", "")).strip("_")
    if slug == "pennsylvania": slug = "pa"
    if slug in done: rows.append(done[slug]); continue
    base = "https://www.davidrumsey.com/luna/servlet/iiif/" + r["id"]
    f = f"{out}/clason1926_{slug}.jpg"
    if not os.path.exists(f):
        subprocess.run([sys.executable, "-I", "scripts/maps/03_fetch_iiif.py", base, f, "2048"], check=True)
    sha = hashlib.sha256(open(f, "rb").read()).hexdigest()[:16]
    hf = f"maps/scans/clason1926/clason1926_{slug}.jpg"
    api.upload_file(path_or_fileobj=f, path_in_repo=hf, repo_id="captgouda24/newspaper-ads-data", repo_type="dataset")
    rows.append(dict(slug=slug, rumsey_id=r["id"], title=t[:110], hf_path=hf, mb=round(os.path.getsize(f)/1e6, 1), sha256_16=sha))
    print(slug, rows[-1]["mb"], flush=True)
    with open("work/maps/clason1926_sheets.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
