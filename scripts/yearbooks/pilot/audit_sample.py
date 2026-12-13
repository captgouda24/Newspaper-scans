#!/usr/bin/env python3
"""Stage 0: sample audit of in-scope 1920-1940 yearbooks.

  sample   draw the stratified random sample -> data/yearbooks/pilot/audit_sample.csv (seed 20261213)
  fetch    fetch 4 thumbnails (300 px wide) per book at 15/30/45/60% of the scan, >=1 s apart, cached in
           $YB_PILOT_CACHE/audit/<id>/; then build one contact sheet per book (audit/sheets/<id>.jpg)

KCHistory's own images are not used (its viewer images need per-asset tokens; not used). KC-area schools are
audited through their Internet Archive copies (stratum kc_ia).
"""
import csv, json, os, random, sys, io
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


CANDIDATES = """memoirsofouralma1938newb flicker1932glou northandoverhigh1935nort beverlega1939unse brownieyearbook1932unse
cathedralhighsch1939unse bluewhiteyearboo1934cent pennantannual1924elkh enem1925nort tropaeum1930butl pennantannual1937elkh
LWHS1932 JHS1934 EMHS1928Images warwick1927morr chainthe1928lane handlianthehand_2 aurora14brid warwick1939morr
souvenir1922reid cattales19301930newh hillife19371937chap chsiteserial12cary NewarkCentral192908 NewarkBarringer193301
NewarkWeequahic193806 centralian1923cent LHSAnnual1925 LHSAnnual1935 noreaster1938kans
classmates-yearbook-31523-1924-commerce-high-school classmates-yearbook-60254-1930-morton-high-school
classmates-yearbook-53217-1938-durham-high-school""".split()


def candidates():
    """Pilot candidates (drawn by state with seed 7 in a one-off listing, plus the Kansas City IA copies), audited
    with the same thumbnails as the random sample -> data/yearbooks/pilot/pilot_candidates.csv"""
    inv = {x["id"]: x for x in csv.DictReader(open(INVENTORY))}
    out = []
    for i in CANDIDATES:
        x = inv[i]
        out.append({"stratum": "candidate", "pool_size": "", **{k: x[k] for k in
                    ("source", "id", "url", "title", "school", "town", "state", "year", "page_count", "classmates", "collection")}})
    with open(DATA / "pilot_candidates.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print(len(out))


def fetch():
    from PIL import Image, ImageDraw
    src = os.environ.get("AUDIT_CSV", "audit_sample.csv")
    rows = list(csv.DictReader(open(DATA / src)))
    sheets = CACHE / "audit" / ("sheets" if src == "audit_sample.csv" else "cand_sheets")
    sheets.mkdir(parents=True, exist_ok=True)
    k, s = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (1, 0)   # shard: books i % k == s
    for i, x in enumerate(rows):
        if i % k != s:
            continue
        n = int(x["page_count"] or 0) or int(json.loads(get(f"https://archive.org/metadata/{x['id']}",
                 CACHE / "ia_meta" / f"{x['id']}.json")).get("metadata", {}).get("imagecount") or 104)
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
        for c, (leaf, im) in enumerate(ims):
            im.thumbnail((300, h))
            sheet.paste(im, (c * 310, 20))
            d.text((c * 310 + 2, 2), f"leaf {leaf}/{n}", fill="black")
        sheet.save(sheets / f"{i:03d}_{x['id']}.jpg", quality=80)
        print(i, x["id"], len(ims), flush=True)


if __name__ == "__main__":
    {"sample": sample, "fetch": fetch, "candidates": candidates}[sys.argv[1]]()
