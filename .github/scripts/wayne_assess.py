"""Assess the collected Wayne, Nebraska issues (data/sources/wayne_files.csv) for local market columns.

  python3 -I .github/scripts/wayne_assess.py signals [--tmp DIR]   # per issue, from its text layer on HF (private
                                                                    # captgouda24/newspaper-scans-data, wayne/...txt):
                                                                    # output/wayne_collect/market_signals.csv (resumable)
  python3 -I .github/scripts/wayne_assess.py summary                # output/wayne_collect/summary_by_title_year.csv

Signals (the text layer is OCR of microfilm, often rough, so these are indicators, not counts of quotations):
  market_heading         a MARKETS / MARKET REPORT style heading (wayne_collect.MKT_HEAD)
  commodity_price_lines  commodity names followed within 30 characters by a price (wayne_collect.CPRICE)
  local_heading          "Wayne/Local/Home Market(s)", "market(s) corrected", "prices paid at/by", "Wayne prices"
  distant_mentions       Omaha / South Omaha / Chicago / Sioux City / Kansas City / St. Joseph next to market words,
                         plus 1 if the issue has >= 3 terminal-market style "$5.25@6.65" quotations
likely_local_market = local_heading > 0, or (commodity_price_lines >= 3 and distant_mentions == 0).
"""
import argparse, collections, csv, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wayne_collect as w  # noqa: E402

LOCAL = re.compile(r"(?i)\b(?:wayne|local|home)\s+(?:grain\s+)?markets?\b|\bmarkets?\s+(?:corrected|report(?:ed)?\s+by)\b|"
                   r"\bprices?\s+paid\s+(?:at|by|in)\b|\bwayne\s+prices\b|\bquotations\s+(?:at|in)\s+wayne\b")
DISTANT = re.compile(r"(?i)\b(?:south\s+omaha|omaha|chicago|sioux\s+city|kansas\s+city|st\.?\s+joseph)\b[^\n]{0,40}"
                     r"\b(?:market|live\s*stock|grain|cattle|hogs)\b")
RANGE = re.compile(r"\$\s?\d+[.,]\d\d\s?@\s?\$?\d")
SIG = "output/wayne_collect/market_signals.csv"
COLS = ["url", "title", "date", "hf_txt", "text_chars", "market_heading", "commodity_price_lines", "local_heading",
        "distant_mentions", "likely_local_market"]


def signals(text):
    h, l = w.market_stats(text)
    segs = [g.strip() for ln in text.splitlines() for g in re.split(r"\s{3,}", ln) if g.strip()]
    loc = sum(1 for g in segs if LOCAL.search(g))
    dist = sum(1 for g in segs if DISTANT.search(g))
    dist += len(RANGE.findall(text)) >= 3      # terminal-market style "$5.25@6.65" quotations
    return h, l, loc, dist, int(loc > 0 or (l >= 3 and dist == 0))


def cmd_signals(tmp):
    from huggingface_hub import hf_hub_download
    rows = list(csv.DictReader(open(w.FILES)))
    done = set()
    if os.path.exists(SIG):
        done = {r["url"] for r in csv.DictReader(open(SIG))}
    else:
        os.makedirs(os.path.dirname(SIG), exist_ok=True)
        with open(SIG, "w", newline="") as f:
            csv.writer(f).writerow(COLS)
    with open(SIG, "a", newline="") as f:
        cw = csv.writer(f)
        for i, r in enumerate(rows):
            if r["url"] in done:
                continue
            txt = r["hf_path"][:-4] + ".txt"
            text = ""
            if int(r["text_chars"] or 0) > 0:
                try:
                    p = hf_hub_download(w.HF_REPO, txt, repo_type="dataset", token=os.environ.get("HF_TOKEN", "dummy"),
                                        local_dir=tmp)
                    text = open(p, errors="replace").read()
                    os.remove(p)
                except Exception as e:
                    print("missing", txt, type(e).__name__, flush=True)
                    continue
            cw.writerow([r["url"], r["title"], r["date"], txt, len(text.strip())] + list(signals(text)))
            f.flush()
            if i % 200 == 0:
                print(i, "of", len(rows), flush=True)
    shutil.rmtree(tmp, ignore_errors=True)


def cmd_summary():
    rows = list(csv.DictReader(open(w.FILES)))
    sig = {r["url"]: r for r in csv.DictReader(open(SIG))} if os.path.exists(SIG) else {}
    inv = list(csv.DictReader(open(w.INV), delimiter="\t"))
    listed = collections.Counter((r["title"], r["year"]) for r in inv)
    agg = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        k = (r["title"], r["hf_path"].split("/")[2])
        a, s = agg[k], sig.get(r["url"], {})
        a["collected"] += 1; a["bytes"] += int(r["size"]); a["pages"] += int(r["pages"] or 0)
        a["with_text"] += int(r["text_chars"] or 0) > 500
        a["market_heading"] += int(s.get("market_heading") or 0) > 0
        a["price_lines_ge3"] += int(s.get("commodity_price_lines") or 0) >= 3
        a["local_heading"] += int(s.get("local_heading") or 0) > 0
        a["likely_local_market"] += int(s.get("likely_local_market") or 0)
    cols = ["collected", "bytes", "pages", "with_text", "market_heading", "price_lines_ge3", "local_heading",
            "likely_local_market"]
    with open("output/wayne_collect/summary_by_title_year.csv", "w", newline="") as f:
        cw = csv.writer(f)
        cw.writerow(["title", "year", "listed"] + cols)
        for k in sorted(set(listed) | set(agg)):
            cw.writerow([k[0], k[1], listed.get(k, 0)] + [agg[k][c] for c in cols])
    tot = collections.Counter()
    by_title = collections.defaultdict(collections.Counter)
    for (t, y), a in agg.items():
        tot.update(a); by_title[t].update(a); by_title[t]["years"] += 1
    print("listed", sum(listed.values()), dict(tot))
    for t, b in sorted(by_title.items()):
        print("%-32s years %2d issues %4d pages %5d %.2f GB text %4d heading %4d price>=3 %4d local_heading %4d likely %4d"
              % (t, b["years"], b["collected"], b["pages"], b["bytes"] / 1e9, b["with_text"], b["market_heading"],
                 b["price_lines_ge3"], b["local_heading"], b["likely_local_market"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["signals", "summary"])
    ap.add_argument("--tmp", default="work/wayne/txt")
    a = ap.parse_args()
    cmd_signals(a.tmp) if a.cmd == "signals" else cmd_summary()
