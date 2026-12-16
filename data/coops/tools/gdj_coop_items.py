"""Find "Town, St.—" dateline items about farmers' / co-operative elevator companies in Grain Dealers' Journal OCR
(IA hOCR searchtext + pageindex, as on HF entry/journals_ocr/). Regex only; an approximation.
usage: python3 -I gdj_coop_items.py <ocr_dir> <items_out.csv> <counts_out.csv>"""
import gzip, glob, os, re, sys, csv, json, bisect, collections
d, out_items, out_counts = sys.argv[1:4]
STMAP = {"Ia": "IA", "Iowa": "IA", "Kan": "KS", "Kans": "KS", "Neb": "NE", "Nebr": "NE", "Mo": "MO", "Ill": "IL", "O": "OH",
         "Ohio": "OH", "Mich": "MI", "Minn": "MN", "ND": "ND", "SD": "SD", "Ind": "IN", "Wis": "WI", "Okla": "OK"}
# same dateline pattern as scripts/entry_surplus/datelines.py
pat = re.compile(r"([A-Z][a-z]+(?: [A-Z][a-z]+){0,2}), (Ia|Iowa|Kans?|Nebr?|Mo|Ill|O|Ohio|Mich|Minn|N\. ?D|S\. ?D|Ind|Wis|Okla)\.?\s?[—–-]{1,2}\s?([^\n]{0,600}?)(?=(?:[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}, [A-Z][a-z.]{1,5}\s?[—–-])|$)")
COOP = re.compile(r"farmers[’'`]?\s*(co-?\s?op|elevator|elev|eltr|grain|union|exchange|equity|mercantile|supply|shipping|society|assn|ass'n|association|company|co\b)|co-?\s?operative|\bequity\b|farmers[’'`]? union", re.I)
NEW = re.compile(r"organiz|incorporat|\bformed\b|articles of|capital stock|capital of|\$\s?[\d,]+ capital|will build|are building|is building|to build|plan(s|ning)? to (build|erect)|erect(ing|ion)? (an? )?(new )?(elevator|eltr)|bought|bot |purchased|has taken over|have taken over", re.I)
ORG = re.compile(r"organiz|incorporat|\bformed\b|articles of|capital stock|capital of|\$\s?[\d,]+ capital", re.I)
rows = []; cnt = collections.Counter()
for f in sorted(glob.glob(os.path.join(d, "grain-feed-journals_*_hocr_searchtext.txt.gz"))):
    iid = os.path.basename(f).split("_hocr")[0]
    m_ = re.search(r"_(\d{4})-(\d{2})-(\d{2})", iid)
    if not m_:
        continue
    date = "-".join(m_.groups()); year = int(m_.group(1))
    if year > 1922:
        continue
    t = gzip.open(f, "rt", errors="replace").read()
    try:
        pidx = json.load(gzip.open(f.replace("searchtext.txt.gz", "pageindex.json.gz"), "rt"))
        starts = [p[0] for p in pidx]
    except Exception:
        starts = []
    flat = t.replace("\n", " ")
    for m in pat.finditer(flat):
        st = STMAP.get(m.group(2).replace(" ", "").replace(".", ""), m.group(2))
        body = m.group(3)
        cnt[(year, st, "items")] += 1
        if not COOP.search(body):
            continue
        cnt[(year, st, "coop_any")] += 1
        org = bool(ORG.search(body)); new = bool(NEW.search(body))
        if org: cnt[(year, st, "coop_org")] += 1
        if new: cnt[(year, st, "coop_new_or_build_or_buy")] += 1
        leaf = bisect.bisect_right(starts, m.start()) - 1 if starts else ""
        rows.append([iid, date, year, m.group(1), st, int(org), int(new), leaf, body[:300].strip()])
with open(out_items, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["ia_id", "date", "year", "town", "state", "kw_organized", "kw_new_build_buy", "ocr_leaf", "snippet"]); w.writerows(rows)
ys = sorted({k[0] for k in cnt}); ss = sorted({k[1] for k in cnt})
with open(out_counts, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["year", "state", "dateline_items", "coop_items", "coop_organized_items", "coop_new_build_buy_items"])
    for y in ys:
        for s in ss:
            if cnt[(y, s, "items")]:
                w.writerow([y, s, cnt[(y, s, "items")], cnt[(y, s, "coop_any")], cnt[(y, s, "coop_org")], cnt[(y, s, "coop_new_or_build_or_buy")]])
print(len(rows), "coop items")
