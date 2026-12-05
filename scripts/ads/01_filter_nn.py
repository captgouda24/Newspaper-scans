"""Stream Newspaper Navigator ad boxes for one year from Hugging Face and keep only ads from a set of LCCNs.

Source: https://huggingface.co/datasets/davanstrien/newspaper_navigator  ({year}_ads.jsonl.gz; LoC Newspaper Navigator,
Lee et al. 2020, boxes with detection score >= 0.9, CA OCR inside the box).
Adds: iiif_region_url (crop of the ad from tile.loc.gov), price_score (heuristic count of price-like patterns in OCR).
Usage: python3 -I scripts/ads/01_filter_nn.py YEAR LCCN_FILE OUT_DIR
"""
import gzip, json, re, sys, requests, os
year, lccn_file, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
keep = {l.strip() for l in open(lccn_file) if l.strip()}
UNITS = set("c ct cts cent cents lb lbs pound pounds doz dozen yd yds yard yards bbl barrel sack sacks can cans pkg pkgs each pair pr per bu bushel gal gallon qt quart pt box boxes bar bars ton tons cwt suit suits".split())
num = re.compile(r"^\$?\d{1,5}[c¢]?$")

def price_score(tokens):
    t = [x.lower().strip(".,:;") for x in tokens]
    s = 0
    for i, x in enumerate(t):
        if x.startswith("$") and any(ch.isdigit() for ch in x):
            s += 1
        elif num.match(x):
            if x.endswith(("c", "¢")): s += 1
            elif any(y in UNITS for y in t[i + 1:i + 3]): s += 1
        if x == "per": s += 0.5
    return s

def iiif(fp, box):
    # fp: {batch}/data/{lccn}/{reel}/{dateed}/{seq}/xxx.jpg
    p = fp.split("/")
    batch, lccn, reel, dateed, seq = p[0], p[2], p[3], p[4], p[5]
    aw = batch.split("_")[0]
    x0, y0, x1, y1 = box
    reg = f"pct:{x0*100:.3f},{y0*100:.3f},{(x1-x0)*100:.3f},{(y1-y0)*100:.3f}"
    return f"https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{batch}:data:{lccn}:{reel}:{dateed}:{seq}/{reg}/pct:50/0/default.jpg"

u = f"https://huggingface.co/datasets/davanstrien/newspaper_navigator/resolve/main/{year}_ads.jsonl.gz"
os.makedirs(out_dir, exist_ok=True)
outp = os.path.join(out_dir, f"{year}_candidates.jsonl.gz")
n = k = 0
# download with the resumable HF client (long streams through the proxy can be reset mid-transfer), then filter locally
from huggingface_hub import hf_hub_download
raw = hf_hub_download("davanstrien/newspaper_navigator", f"{year}_ads.jsonl.gz", repo_type="dataset",
                      token="dummy", local_dir=os.path.join(out_dir, "_raw"))
with gzip.open(raw, "rt") as src, gzip.open(outp + ".part", "wt") as out:
    for line in src:
        n += 1
        d = json.loads(line)
        if d.get("lccn") not in keep:
            continue
        d.pop("url", None)
        d["price_score"] = price_score(d.get("ocr") or [])
        d["n_tokens"] = len(d.get("ocr") or [])
        d["iiif_region_url"] = iiif(d["filepath"], d["box"])
        out.write(json.dumps(d) + "\n"); k += 1
os.replace(outp + ".part", outp)
os.remove(raw)
print(f"{year}: scanned {n} ads, kept {k} from {len(keep)} lccns -> {outp}")
