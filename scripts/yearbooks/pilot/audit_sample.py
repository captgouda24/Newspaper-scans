#!/usr/bin/env python3
"""Stage 0: sample audit of in-scope 1920-1940 yearbooks.

  sample   draw the stratified random sample -> data/yearbooks/pilot/audit_sample.csv (seed 20261213)
  fetch    fetch 4 thumbnails (300 px wide) per book at 15/30/45/60% of the scan, >=1 s apart, cached in
           $YB_PILOT_CACHE/audit/<id>/; then build one contact sheet per book (audit/sheets/<id>.jpg)

KCHistory's own images are not used (its viewer images need per-asset tokens; not used). KC-area schools are
audited through their Internet Archive copies (stratum kc_ia).
"""
import csv, random, sys, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA, INVENTORY, get, thumb_url

STRATA = [("ia_regular", 45), ("ia_classmates", 20), ("digitalnc", 15), ("newark_pl", 10), ("texas_portal", 10),
          ("kc_ia", 5)]
FRACS = (0.15, 0.30, 0.45, 0.60)


def stratum(x):
    if x["source"] == "internet_archive":
        if x["town"].lower().startswith("kansas city"):
            return "kc_ia"
        return "ia_classmates" if x["classmates"] == "1" else "ia_regular"
    return x["source"]


def sample():
    rows = [x for x in csv.DictReader(open(INVENTORY)) if x["in_scope"] == "1" and x["year"]
            and 1920 <= int(x["year"]) <= 1940]
    rng = random.Random(20261213)
    out = []
    for s, n in STRATA:
        pool = sorted([x for x in rows if stratum(x) == s], key=lambda x: x["id"])
        pick = rng.sample(pool, min(n, len(pool)))
        for x in pick:
            out.append({"stratum": s, "pool_size": len(pool), **{k: x[k] for k in
                        ("source", "id", "url", "title", "school", "town", "state", "year", "page_count", "classmates", "collection")}})
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "audit_sample.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    print(len(out), "books")


def fetch():
    from PIL import Image, ImageDraw
    rows = list(csv.DictReader(open(DATA / "audit_sample.csv")))
    sheets = CACHE / "audit" / "sheets"; sheets.mkdir(parents=True, exist_ok=True)
    for i, x in enumerate(rows):
        n = int(x["page_count"] or 104)
        ims = []
        for fr in FRACS:
            leaf = max(1, int(n * fr))
            dest = CACHE / "audit" / x["id"] / f"{leaf:04d}.jpg"
            try:
                b = get(thumb_url(x["source"], x["id"], leaf), dest)
                ims.append((leaf, Image.open(io.BytesIO(b)).convert("RGB")))
            except Exception as e:
                print("FAIL", x["id"], leaf, e, flush=True)
        if not ims:
            continue
        h = 420
        sheet = Image.new("RGB", (4 * 310, h + 20), "white")
        d = ImageDraw.Draw(sheet)
        for k, (leaf, im) in enumerate(ims):
            im.thumbnail((300, h))
            sheet.paste(im, (k * 310, 20))
            d.text((k * 310 + 2, 2), f"leaf {leaf}/{n}", fill="black")
        sheet.save(sheets / f"{i:03d}_{x['id']}.jpg", quality=80)
        print(i, x["id"], len(ims), flush=True)


if __name__ == "__main__":
    {"sample": sample, "fetch": fetch}[sys.argv[1]]()
