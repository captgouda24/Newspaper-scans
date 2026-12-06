#!/usr/bin/env python3
"""What share of the PRICES on collaborator-finished pages lies inside Newspaper Navigator (NN) ad boxes?

The earlier audit (output/ads_recall/summary.md) counted ads. Prices are what we want, and big display ads carry
many of them, so coverage weighted by prices can differ a lot from coverage weighted by ads.

Inputs
  * finished ads_page results on the queue branch: results/ads_page/<task>/<page_id>/{page.json,aNNN.json}
  * NN ad boxes (score >= 0.9 release) from the public HF dataset davanstrien/newspaper_navigator, {year}_ads.jsonl.gz,
    streamed and filtered to our papers
  * reel image numbers per page from the LoC item records (www.loc.gov/item/<lccn>/<date>/ed-<n>/?fo=json),
    because NN numbers pages by reel image, not page within issue
Matching follows the audit: an ad is covered if its centre lies in an NN box and the box covers >= 50% of its area.

Usage: python3 -I scripts/ads/recall/06_price_coverage.py <queue results/ads_page dir> <outdir> [--cache DIR]
"""
import argparse, collections, csv, glob, gzip, json, os, subprocess, sys, time

NN = "https://huggingface.co/datasets/davanstrien/newspaper_navigator/resolve/main/{year}_ads.jsonl.gz"
ITEM = "https://www.loc.gov/item/{lccn}/{date}/ed-{ed}/?fo=json"
# issues whose pages were read from the wrong image before the fetcher fix (2026-12-06 scan); skipped
BAD_ISSUES = {("sn84020594", "1872-05-11"), ("sn85042354", "1910-04-01"), ("sn85042354", "1910-10-01")}


def load(p):
    b = open(p, "rb").read()
    try:
        return json.loads(b.decode("utf-8"))
    except UnicodeDecodeError:
        return json.loads(b.decode("cp1252"))


def curl_json(url, tries=4):
    for k in range(tries):
        r = subprocess.run(["curl", "-sfL", "--max-time", "60", url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            try:
                return json.loads(r.stdout)
            except ValueError:
                pass
        time.sleep(3 * (k + 1))
    return None


def reel_seqs(lccn, date, ed, cache):
    f = os.path.join(cache, f"item_{lccn}_{date}_{ed}.json")
    if os.path.exists(f):
        return json.load(open(f))
    d = curl_json(ITEM.format(lccn=lccn, date=date, ed=ed))
    time.sleep(1)
    out = []
    if d:
        for files in d["resources"][0]["files"]:
            info = [x.get("info") for x in files if x.get("info")]
            if info:
                out.append(int(info[0].split(":")[-1].split("/")[0]))
    json.dump(out, open(f, "w"))
    return out


def covered(ad, boxes):
    x0, y0, x1, y1 = ad
    if x1 <= x0 or y1 <= y0:
        return False
    cx, cy, area = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * (y1 - y0)
    for b in boxes:
        if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
            ix = max(0, min(x1, b[2]) - max(x0, b[0])); iy = max(0, min(y1, b[3]) - max(y0, b[1]))
            if ix * iy >= 0.5 * area:
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results"); ap.add_argument("outdir"); ap.add_argument("--cache", default="/tmp/nn_cache")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True); os.makedirs(a.cache, exist_ok=True)

    pages = {}
    for p in glob.glob(os.path.join(a.results, "*", "*", "page.json")):
        d = load(p)
        if d.get("fetch_failed") or (d["lccn"], d["pub_date"]) in BAD_ISSUES:
            continue
        ed = int(d["page_id"].split("_e")[-1].split("_")[0]) if "_e" in d["page_id"] else 1
        ads = [load(f) for f in sorted(glob.glob(os.path.join(os.path.dirname(p), "a*.json")))]
        pages[d["page_id"]] = dict(lccn=d["lccn"], date=d["pub_date"], ed=ed, seq=int(d["page_seq"]), ads=ads)
    lccns = {v["lccn"] for v in pages.values()}
    years = sorted({v["date"][:4] for v in pages.values()})
    print(f"{len(pages)} pages, {sum(len(v['ads']) for v in pages.values())} ads, papers {sorted(lccns)}, years {years}",
          file=sys.stderr)

    # reel image number of each page
    for v in pages.values():
        seqs = reel_seqs(v["lccn"], v["date"], v["ed"], a.cache)
        v["reel_seq"] = seqs[v["seq"] - 1] if len(seqs) >= v["seq"] else None

    # NN boxes for our papers
    boxes = collections.defaultdict(list)
    for y in years:
        f = os.path.join(a.cache, f"nn_{y}_ours.jsonl")
        if not os.path.exists(f):
            cmd = f"curl -sfL '{NN.format(year=y)}' | gzip -dc | grep -E '\"lccn\": \"({'|'.join(sorted(lccns))})\"' > '{f}.part'"
            subprocess.run(["bash", "-o", "pipefail", "-c", cmd])
            os.replace(f + ".part", f)
        for line in open(f):
            r = json.loads(line)
            boxes[(r["lccn"], r["pub_date"], int(r["edition_seq_num"]), int(r["page_seq_num"]))].append(r["box"])

    rows = []
    for pid, v in sorted(pages.items()):
        bx = boxes.get((v["lccn"], v["date"], v["ed"], v["reel_seq"]), [])
        for ad in v["ads"]:
            b = ad.get("bbox") or [0, 0, 0, 0]
            n_priced = sum(1 for i in ad.get("items", []) if i.get("priced")) + len(ad.get("rates", []) or [])
            area = max(0, (b[2] - b[0]) * (b[3] - b[1]))
            rows.append(dict(page_id=pid, year=v["date"][:4], lccn=v["lccn"], reel_seq=v["reel_seq"],
                             nn_boxes_on_page=len(bx), ad_id=ad.get("ad_id"), format=ad.get("format"),
                             area=round(area, 5), n_prices=n_priced, covered=int(covered(b, bx))))
    with open(os.path.join(a.outdir, "ad_coverage.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    def share(sel, weight):
        tot = sum(weight(r) for r in sel); cov = sum(weight(r) for r in sel if r["covered"])
        return cov, tot, (100 * cov / tot if tot else 0)
    lines = []
    def table(title, key):
        lines.append(f"\n### {title}\n\n| {title.split(' by ')[-1]} | pages | ads | ads covered | prices | prices covered |\n|---|---|---|---|---|---|")
        groups = collections.OrderedDict()
        for r in sorted(rows, key=lambda r: str(key(r))):
            groups.setdefault(key(r), []).append(r)
        groups["all"] = rows
        for g, sel in groups.items():
            ca, ta, pa = share(sel, lambda r: 1)
            cp, tp, pp = share(sel, lambda r: r["n_prices"])
            lines.append(f"| {g} | {len({r['page_id'] for r in sel})} | {ta} | {pa:.0f}% | {tp} | {pp:.0f}% |")
    table("Coverage by year", lambda r: r["year"])
    table("Coverage by format", lambda r: r["format"])
    def sz(r):
        x = r["area"]
        return "a <0.5%" if x < .005 else "b 0.5-2%" if x < .02 else "c 2-8%" if x < .08 else "d >=8%"
    table("Coverage by ad size (share of page)", sz)
    nopage = len({r["page_id"] for r in rows if r["nn_boxes_on_page"] == 0})
    unmatched = sum(1 for v in pages.values() if v["reel_seq"] is None)
    head = (f"# Price coverage of Newspaper Navigator ad boxes on collaborator-finished pages\n\n"
            f"{len(pages)} pages, {len(rows)} ads, {sum(r['n_prices'] for r in rows)} prices (priced items + rates). "
            f"Pages with no NN box at all: {nopage}. Pages whose reel image could not be found: {unmatched}.\n")
    open(os.path.join(a.outdir, "tables.md"), "w").write(head + "\n".join(lines) + "\n")
    print(head + "\n".join(lines))


if __name__ == "__main__":
    main()
