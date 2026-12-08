"""Score every screening method page by page against the gold standard (full-resolution reading of every tile,
out/issue.json, schema market_fullcheck/v1).

  python3 scripts/markets/screen_test/score.py ISSUE_DIR [ISSUE_DIR ...] [--csv OUT.csv]

Methods: loc (LoC OCR -> prelocate regions, as the queue does now; also by OCR band), tess (tesseract price-block
screen; it can only tell "a market" apart, not local vs distant), lowres_<tag> (low-resolution model readers).
Positive = the page has a LOCAL market report. Recall (share of gold local pages the method flags) is what matters for
a screen; precision tells how much reading the method saves.
"""
import argparse, collections, csv, glob, json, os

ap = argparse.ArgumentParser()
ap.add_argument("issues", nargs="+"); ap.add_argument("--csv")
a = ap.parse_args()

rows = []
for idir in a.issues:
    gold_f = os.path.join(idir, "out", "issue.json")
    if not os.path.exists(gold_f):
        continue
    G = json.load(open(gold_f))
    P = json.load(open(os.path.join(idir, "params.json")))
    gpage = {p["page_seq"]: p.get("market_report", "none") for p in G.get("pages", [])}
    for r in G.get("reports", []):        # the reports list wins over the per-page label
        s = r["page_seq"]; cur = gpage.get(s, "none")
        kind = "distant" if r.get("distant") else "local"
        if kind == "local" and not r.get("rows"):
            continue
        gpage[s] = kind if cur in ("none", kind) else "both"
    low = {}
    for f in glob.glob(os.path.join(idir, "out", "lowres_*.pages.jsonl")):     # page lines, written as the reader goes
        tag = os.path.basename(f)[7:-12]
        m = {}
        for line in open(f):
            try:
                x = json.loads(line); m[int(x["page_seq"])] = x.get("market_report", "none")
            except (ValueError, KeyError, TypeError):
                pass
        if m:
            low[tag] = m
    for pg in P["pages"]:
        s = pg["page_seq"]; d = os.path.join(idir, "pages", pg["page_id"])
        g = gpage.get(s, "none")
        row = {"issue": P["task_id"], "page_seq": s, "gold": g, "gold_local": g in ("local", "both"),
               "gold_any": g != "none"}
        if os.path.exists(os.path.join(d, "loc.json")):
            L = json.load(open(os.path.join(d, "loc.json")))
            row.update(loc_any=L["flag"], loc_local=L["flag_local"], ocr_band=L.get("ocr_band") or ("no_ocr" if not L.get("ocr") else "?"),
                       ocr_q=L.get("ocr_q"))
        if os.path.exists(os.path.join(d, "tess.json")):
            T = json.load(open(os.path.join(d, "tess.json")))
            row.update(tess_any=T["flag"])
        for tag, m in low.items():      # a page the reader never recorded is not scored for that reader
            if s not in m:
                continue
            v = m[s]
            row[f"lowres_{tag}_local"] = v in ("local", "both"); row[f"lowres_{tag}_any"] = v != "none"
        rows.append(row)

if a.csv and rows:
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k not in ("issue", "page_seq", "gold"), k))
    with open(a.csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)


def stat(name, pred_key, gold_key, subset=None):
    rs = [r for r in rows if pred_key in r and (subset is None or subset(r))]
    if not rs:
        return
    tp = sum(r[pred_key] and r[gold_key] for r in rs); fn = sum((not r[pred_key]) and r[gold_key] for r in rs)
    fp = sum(r[pred_key] and not r[gold_key] for r in rs)
    pos = tp + fn
    rec = f"{tp}/{pos} = {tp / pos:.0%}" if pos else "n/a"
    print(f"  {name:38} pages {len(rs):4}  recall {rec:14} false alarms {fp:3} (flags {tp + fp} pages)")


print(f"{len(rows)} pages scored; gold local pages {sum(r['gold_local'] for r in rows)}, "
      f"pages with any market {sum(r['gold_any'] for r in rows)}")
print("LOCAL report pages:")
stat("loc (LoC OCR regions, non-distant)", "loc_local", "gold_local")
stat("loc (any region)", "loc_any", "gold_local")
for band in ("good", "fair", "poor", "no_ocr"):
    stat(f"loc any region, OCR band {band}", "loc_any", "gold_local", lambda r, b=band: r.get("ocr_band") == b)
stat("tess (any price block)", "tess_any", "gold_local")
for r in rows:
    if "loc_any" in r and "tess_any" in r:
        r["_lt"] = r["loc_any"] or r["tess_any"]
stat("loc OR tess (any)", "_lt", "gold_local")
for tag in sorted({k[7:-6] for r in rows for k in r if k.startswith("lowres_") and k.endswith("_local")}):
    stat(f"lowres {tag} (local)", f"lowres_{tag}_local", "gold_local")
    stat(f"lowres {tag} (any market)", f"lowres_{tag}_any", "gold_local")
print("ANY market report pages (local or distant):")
stat("loc (any region)", "loc_any", "gold_any")
stat("tess", "tess_any", "gold_any")
for tag in sorted({k[7:-4] for r in rows for k in r if k.startswith("lowres_") and k.endswith("_any")}):
    stat(f"lowres {tag}", f"lowres_{tag}_any", "gold_any")
