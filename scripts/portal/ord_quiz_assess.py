#!/usr/bin/env python3
"""Quick assessment of the Ord Quiz monthly PDFs (private HF dataset captgouda24/newspaper-scans-data, ord_quiz/):
split each monthly PDF into weekly issues and find pages that may hold a local market report. Read-only with respect
to the reading pipeline and the queue (see notes/ord_quiz.md).

Per PDF (downloaded from HF one at a time, deleted after): pdftotext -bbox-layout -> per page minimal ALTO (the same
conversion as scripts/portal/adv_scrape.py on claude/nebraska-sources) -> scripts/markets/prelocate.page_regions (the
project's region finder; regions flagged distant_hint are wire quotes from Omaha, Chicago...). Plus a plain keyword
screen on the page text: a local market header ("Ord Markets", "Local Markets", "Market Report", "Home Markets",
"markets corrected") and a commodity-price cluster (wheat, corn, oats, hogs, butter, eggs... each followed closely by a
price) with no distant-market word nearby.

Issue split: a page is a front page if its first ~250 words carry the dateline ("ORD, NEBRASKA, FRIDAY, JUNE 17,
1898"), the masthead ("Established April 6, 1882") or "VOL. nn, NO. nn". Page 1 always starts an issue; a segment
longer than 1.5x the month's nominal issue length (pages / expected issues) is split evenly.

usage: nice -n 19 python3 scripts/portal/ord_quiz_assess.py --work DIR [--only 1898_06]
writes data/portal/ord_quiz/pages.tsv.gz, data/portal/ord_quiz/issues.tsv
"""
import argparse, calendar, collections, csv, datetime as dt, gzip, html, json, os, re, statistics, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
REPO = "captgouda24/newspaper-scans-data"
GAP = 0.2
MONTHS = "JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split()
DAYS = "MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY".split()
DATELINE = re.compile(r"(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)[A-Z]{0,2}DAY[\s.,]{1,4}(" + "|".join(m[:3] for m in MONTHS)
                      + r")[A-Z]*\.?[\s.,]{0,3}(\d{1,2})[\s.,]{1,4}(1[89]\d\d)", re.I)
MASTHEAD = re.compile(r"Est[a-z]{0,3}bl[a-z]{0,3}shed\s+April\s+6", re.I)
VOLNO = re.compile(r"\bVOL\.?\s*[\dIVXLl]{1,4}\s*[.,]\s*N[Oo0]\.?\s*\d{1,3}\b")
HEAD = re.compile(r"\b(ord|local|home|our)\s+markets?\b|\bmarket\s+reports?\b|\bmarkets?\s+corrected\b|"
                  r"\bcorrected\s+(weekly|every)\b|\bproduce\s+market\b|\bprices\s+paid\b", re.I)
COMS = r"wheat|corn|popcorn|oats|rye|barley|hogs|cattle|steers|cows|butter|eggs|potatoes|hay|chickens|hens|springs|flour|cream"
PRICE = re.compile(r"\b(" + COMS + r")\b[^A-Za-z0-9$]{0,25}(?:[a-z ,.()-]{0,20})?(\$\s?\d|\d{1,3}\s?[c¢]\b|\d+\.\d\d|"
                   r"\d{1,2}\s?(?:to|@|-)\s?\d{1,3}\b|\d{2,3}\b)", re.I)
DIST = re.compile(r"chicago|kansas city|omaha|st\.? louis|new york|minneapolis|duluth|liverpool|receipts|no\.\s?[234]\b",
                  re.I)


def bbox_to_alto(xhtml):
    """One <page> of pdftotext -bbox-layout -> (minimal ALTO, words, page text in reading order)."""
    pg = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', xhtml)
    PW, PH = float(pg.group(1)), float(pg.group(2))
    out = [f'<alto><Layout><Page WIDTH="{PW}" HEIGHT="{PH}"><PrintSpace>']
    nw, lines = 0, []
    for b in re.finditer(r'<block xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</block>', xhtml,
                         re.S):
        bx0, by0, bx1, by1 = map(float, b.groups()[:4])
        out.append(f'<TextBlock HPOS="{bx0}" VPOS="{by0}" WIDTH="{bx1 - bx0}" HEIGHT="{by1 - by0}">')
        for l in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>',
                             b.group(5), re.S):
            x0, y0, x1, y1 = map(float, l.groups()[:4])
            lw = []
            for wd in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',
                                  l.group(5)):
                a, bb, c, d = map(float, wd.groups()[:4]); t = html.unescape(wd.group(5))
                if lw and (len(t) <= 2 or len(lw[-1][0]) <= 2) and a - lw[-1][2] < GAP * (d - bb):
                    q = lw[-1]; q[0] += t; q[2] = max(q[2], c); q[1] = min(q[1], bb); q[3] = max(q[3], d)
                else:
                    lw.append([t, bb, c, d, a])
            nw += len(lw)
            lines.append(" ".join(w[0] for w in lw))
            out.append(f'<TextLine HPOS="{x0}" VPOS="{y0}" WIDTH="{x1 - x0}" HEIGHT="{y1 - y0}">'
                       + "".join(f'<String CONTENT="{html.escape(w[0], quote=True)}"/>' for w in lw) + "</TextLine>")
        out.append("</TextBlock>")
    out.append("</PrintSpace></Page></Layout></alto>")
    return "".join(out), nw, "\n".join(lines)


def screen_text(txt):
    """(local header found, commodity-price cluster without distant words: best cluster's commodity count, snippet)."""
    head = any(not DIST.search(txt[max(0, m.start() - 30): m.end()]) for m in HEAD.finditer(txt))   # not "South Omaha Market Report"
    best, snip = 0, ""
    ms = list(PRICE.finditer(txt))
    for i, m in enumerate(ms):
        win = [x for x in ms[i:] if x.start() - m.start() < 500]
        coms = {x.group(1).lower() for x in win}
        ctx = txt[max(0, m.start() - 150): win[-1].end() + 50]
        if len(coms) > best and not DIST.search(ctx):
            best, snip = len(coms), re.sub(r"\s+", " ", ctx)[:200]
    return head, best, snip


def front_info(txt):
    first = " ".join(txt.split()[:250])
    m = DATELINE.search(first)
    date = ""
    if m:
        mon = [k for k, x in enumerate(MONTHS) if x.startswith(m.group(2).upper()[:3])][0] + 1
        try:
            date = dt.date(int(m.group(4)), mon, int(m.group(3))).isoformat()
        except ValueError:
            pass
    return bool(m or MASTHEAD.search(first) or VOLNO.search(first)), date


def weekday_dates(year, month, wd):
    months = range(1, 13) if month == "year" else [int(month)]
    return [dt.date(year, m, d) for m in months for d in range(1, calendar.monthrange(year, m)[1] + 1)
            if dt.date(year, m, d).weekday() == wd]


def assess_pdf(pdf, year, month, prelocate, tmp):
    xh = subprocess.run(["pdftotext", "-bbox-layout", str(pdf), "-"], capture_output=True).stdout.decode("utf-8", "replace")
    pages = re.findall(r"<page .*?</page>", xh, re.S)
    rows = []
    for k, px in enumerate(pages, 1):
        alto, nw, txt = bbox_to_alto(px)
        r = dict(year=year, month=month, page=k, words=nw, front=0, dateline="", regions=0, local_regions=0,
                 strong_regions=0, header=0, cluster=0, hint="")
        if nw >= 20:
            r["front"], r["dateline"] = front_info(txt)
            r["front"] = int(r["front"])
            head, best, snip = screen_text(txt)
            r["header"], r["cluster"] = int(head), best
            tmp.write_text(alto)
            try:
                _, regs = prelocate.page_regions(str(tmp), {"page_id": f"ordquiz_{year}{month}_s{k:02d}",
                                                            "page_seq": k, "lccn": "", "language": ["eng"]})
            except Exception as e:
                regs = []; r["hint"] = f"region finder failed: {e}"
            loc = [x for x in regs if not x["distant_hint"]]
            r["regions"], r["local_regions"] = len(regs), len(loc)
            com = re.compile(r"\b(" + COMS + r")\b", re.I)
            r["strong_regions"] = sum(1 for x in loc if len({c.lower() for c in com.findall(x["ocr_hint"])}) >= 2
                                      and len(re.findall(r"\d", x["ocr_hint"])) >= 4)
            r["hint"] = r["hint"] or (loc[0]["ocr_hint"][:160] if loc else snip[:160])
        rows.append(r)
    return rows


def split_issues(rows, year, month, weekday):
    n = len(rows)
    exp = weekday_dates(year, month, weekday)
    nominal = n / max(1, len(exp))
    starts = sorted({1} | {r["page"] for r in rows if r["front"]})
    # drop a "front" that follows another within 2 pages (e.g. a masthead repeated on page 2)
    st = []
    for s in starts:
        if not st or s - st[-1] >= max(3, round(nominal * 0.5)):
            st.append(s)
    segs = []
    for i, s in enumerate(st):
        e = (st[i + 1] - 1) if i + 1 < len(st) else n
        L = e - s + 1
        parts = max(1, round(L / nominal)) if L > 1.5 * nominal else 1
        for j in range(parts):
            a = s + round(j * L / parts); b = s + round((j + 1) * L / parts) - 1
            segs.append((a, b, j == 0))
    out = []
    byp = {r["page"]: r for r in rows}
    used = set()
    for i, (a, b, from_front) in enumerate(segs):
        date = byp[a]["dateline"] if from_front else ""
        if date:
            used.add(date)
        out.append(dict(year=year, month=month, issue_no=i + 1, first_page=a, last_page=b, n_pages=b - a + 1,
                        start_detected=int(from_front and byp[a]["front"] == 1), dateline=date))
    # fill missing dates with the unused expected dates in order (approximate)
    free = [d.isoformat() for d in exp if d.isoformat() not in used]
    for o in out:
        if not o["dateline"] and free:
            o["date_guess"] = free.pop(0)
        else:
            o["date_guess"] = o["dateline"]
    for o in out:
        pg = [byp[p] for p in range(o["first_page"], o["last_page"] + 1)]
        o["pages_with_text"] = sum(1 for r in pg if r["words"] >= 20)
        o["local_region_pages"] = ",".join(str(r["page"]) for r in pg if r["local_regions"])
        o["strong_pages"] = ",".join(str(r["page"]) for r in pg if r["strong_regions"])
        o["header_pages"] = ",".join(str(r["page"]) for r in pg if r["header"])
        o["cluster_pages"] = ",".join(str(r["page"]) for r in pg if r["cluster"] >= 3)
        o["cluster2_pages"] = ",".join(str(r["page"]) for r in pg if r["cluster"] >= 2)
        # likely: a local header ("Ord Market") with >= 2 priced commodities on the page, or >= 3 priced commodities
        # with no distant-market word nearby, or a strong prelocate region on a page with a local header
        hp = set(o["header_pages"].split(",")) - {""}
        o["likely_market"] = int(bool(hp & set(o["cluster2_pages"].split(",")) or o["cluster_pages"]
                                      or hp & set(o["strong_pages"].split(","))))
        o["expected_issues_in_file"] = len(exp)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--csv", default=str(ROOT / "data/sources/ord_quiz_files.csv"))
    ap.add_argument("--out", default=str(ROOT / "data/portal/ord_quiz"))
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    import prelocate
    from huggingface_hub import hf_hub_download
    work = Path(a.work); work.mkdir(parents=True, exist_ok=True)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    files = [r for r in csv.DictReader(open(a.csv)) if r["http_status"] == "200"]
    if a.only:
        files = [r for r in files if f"{r['year']}_{r['month']}" in a.only]
    pages_cache = work / "pages.jsonl"
    done = {}
    if pages_cache.exists():
        for l in open(pages_cache):
            d = json.loads(l); done[(d["year"], d["month"])] = d["rows"]
    for r in files:
        y, m = int(r["year"]), r["month"]
        if (y, m) in done:
            continue
        p = Path(hf_hub_download(REPO, r["hf_path"], repo_type="dataset", local_dir=str(work / "dl")))
        rows = assess_pdf(p, y, m, prelocate, work / "page.xml")
        p.unlink()
        done[(y, m)] = rows
        with open(pages_cache, "a") as fh:
            fh.write(json.dumps({"year": y, "month": m, "rows": rows}) + "\n")
        print(f"{y}-{m}: {len(rows)} pages, {sum(x['words'] >= 20 for x in rows)} with text, "
              f"{sum(x['front'] for x in rows)} fronts, {sum(bool(x['local_regions']) for x in rows)} local-region pages",
              flush=True)
    # publication weekday per year from parsed datelines
    wd = collections.defaultdict(collections.Counter)
    for rows in done.values():
        for x in rows:
            if x["dateline"] and int(x["dateline"][:4]) == int(x["year"]):     # a stray date from another year: skip
                wd[int(x["dateline"][:4])][dt.date.fromisoformat(x["dateline"]).weekday()] += 1
    allpages, issues = [], []
    for (y, m), rows in sorted(done.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        near = sorted((yy for yy in wd if wd[yy]), key=lambda yy: abs(yy - y))      # nearest year with a dateline
        w = wd[near[0]].most_common(1)[0][0] if near else 4
        allpages += rows
        issues += split_issues(rows, y, m, w)
    with gzip.open(out / "pages.tsv.gz", "wt", newline="") as fh:
        wr = csv.DictWriter(fh, list(allpages[0].keys()), delimiter="\t"); wr.writeheader(); wr.writerows(allpages)
    with open(out / "issues.tsv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, list(issues[0].keys()), delimiter="\t"); wr.writeheader(); wr.writerows(issues)
    print(json.dumps({"weekday_by_year": {y: DAYS[c.most_common(1)[0][0]] for y, c in sorted(wd.items()) if c}}))
    print(f"files {len(done)}, pages {len(allpages)}, pages with text {sum(x['words'] >= 20 for x in allpages)}, "
          f"issues {len(issues)}, likely market {sum(i['likely_market'] for i in issues)}")


if __name__ == "__main__":
    main()
