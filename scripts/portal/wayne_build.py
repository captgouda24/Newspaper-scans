#!/usr/bin/env python3
"""City of Wayne (NE) newspaper archive after OCR (notes/wayne.md, steps 2-4): issue table with date confidence,
location of the local market column ("Wayne Market", "Wayne Market Report", "Local Market", commodity-price clusters),
and crops of it. Adapted from scripts/portal/ord_quiz_build.py (branch claude/ord-quiz).

  cache   download the tesseract hOCR tarballs (PRIVATE HF newspaper-scans-data wayne/ocr/) and keep one compact
          line file WORK/lines.jsonl.gz: {file, page, W, H, lines: [[x0, y0, x1, y1, block, conf, text], ...]}
          (file = <title>/<year>/<stem>, the PDF's path under wayne/ without .pdf)
  issues  -> data/portal/wayne/issues.csv
  locate  -> data/portal/wayne/market_locs.csv (one located column per issue at most)
  crops   render each located column from the PDF (300 dpi grey PNG, generous margins, box extended to the column's
          end with the hOCR), upload to the PRIVATE dataset under wayne/market_crops/<title>/<issue_date>_p<page>.png;
          manifest data/portal/wayne/market_crops.csv
  view    render crops locally for a visual check (never uploaded): --key 'title/date' ... or --file F --page N --bbox

Coordinates: bbox = x0 y0 x1 y1 as fractions of the page. Page images and crops stay in the PRIVATE dataset.
  nice -n 19 python3 scripts/portal/wayne_build.py cache|issues|locate|crops --work DIR
"""
import argparse, calendar, collections, csv, datetime as dt, gzip, hashlib, html, json, re, shutil, subprocess, \
    tarfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "captgouda24/newspaper-scans-data"
OUT = ROOT / "data/portal/wayne"
FILES_CSV = ROOT / "data/sources/wayne_files.csv"

# ---------------------------------------------------------------------------------------------------- cache (hOCR)
LINE = re.compile(r"<span class='(?:ocr_line|ocr_header|ocr_caption|ocr_textfloat)' id='[^']*' "
                  r"title=\"bbox (\d+) (\d+) (\d+) (\d+);[^\"]*\">(.*?)</span>\s*(?=<span class='(?:ocr_line|ocr_header|"
                  r"ocr_caption|ocr_textfloat)'|</p>)", re.S)
WORD = re.compile(r"<span class='ocrx_word' id='[^']*' title='bbox \d+ \d+ \d+ \d+; x_wconf (\d+)'>(.*?)</span>", re.S)
CAREA = re.compile(r"<div class='ocr_carea' id='block_\d+_(\d+)'")
PAGE = re.compile(r"title='image \"[^\"]*\"; bbox 0 0 (\d+) (\d+)")


def parse_hocr(x):
    m = PAGE.search(x)
    W, H = (int(m.group(1)), int(m.group(2))) if m else (3000, 4200)
    lines = []
    for p in re.split(r"(?=<div class='ocr_carea')", x):
        b = CAREA.match(p)
        blk = int(b.group(1)) if b else 0
        for l in LINE.finditer(p):
            ws = WORD.findall(l.group(5))
            if not ws:
                continue
            txt = " ".join(html.unescape(re.sub(r"<[^>]+>", "", w[1])) for w in ws).strip()
            if not txt:
                continue
            conf = round(sum(int(w[0]) for w in ws) / len(ws))
            lines.append([int(l.group(1)), int(l.group(2)), int(l.group(3)), int(l.group(4)), blk, conf, txt])
    return W, H, lines


def key_of(hf_path):
    return hf_path[len("wayne/"):-len(".pdf")]


def cmd_cache(a):
    from huggingface_hub import HfApi, hf_hub_download
    work = Path(a.work); work.mkdir(parents=True, exist_ok=True)
    fs = sorted(f for f in HfApi().list_repo_files(REPO, repo_type="dataset") if f.startswith("wayne/ocr/")
                and f.endswith(".tar.gz"))
    out = work / "lines.jsonl.gz"
    have = set()
    if out.exists():
        for l in gzip.open(out, "rt"):
            have.add(json.loads(l)["file"])
    n = 0
    with gzip.open(out, "at") as fh:
        for f in fs:
            key = f[len("wayne/ocr/"):-len(".tar.gz")]
            if key in have:
                continue
            for k in range(4):
                try:
                    p = Path(hf_hub_download(REPO, f, repo_type="dataset", local_dir=str(work / "dl")))
                    break
                except Exception as e:
                    print("retry", f, e); time.sleep(20)
            else:
                continue
            with tarfile.open(p) as tf:
                meta = json.loads(tf.extractfile("meta.json").read())
                for mbr in tf.getmembers():
                    if not mbr.name.endswith(".hocr"):
                        continue
                    k = int(mbr.name[1:5])
                    W, H, lines = parse_hocr(tf.extractfile(mbr).read().decode("utf-8", "replace"))
                    fh.write(json.dumps({"file": key, "page": k, "W": W, "H": H, "ppi": meta.get(str(k), {}).get("ppi"),
                                         "lines": lines}) + "\n")
            have.add(key); n += 1
            p.unlink()
    shutil.rmtree(work / "dl", ignore_errors=True)
    print(f"{len(fs)} OCR files on HF; {n} added; {len(have)} cached")


def load_pages(work):
    P = collections.defaultdict(dict)
    for l in gzip.open(Path(work) / "lines.jsonl.gz", "rt"):
        d = json.loads(l); P[d["file"]][d["page"]] = d
    return P


def iter_files(work):
    """(file key, {page: record}) one OCR file at a time (the cache is written file by file), so the whole archive is
    never held in memory"""
    key, cur = None, {}
    for l in gzip.open(Path(work) / "lines.jsonl.gz", "rt"):
        d = json.loads(l)
        if d["file"] != key:
            if key is not None:
                yield key, cur
            key, cur = d["file"], {}
        cur[d["page"]] = d
    if key is not None:
        yield key, cur


def file_rows():
    return list(csv.DictReader(open(FILES_CSV)))


# ---------------------------------------------------------------------------------------------------- issues
MONTHS = "JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split()
WDAY_RE = re.compile(r"(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)[A-Z]{0,2}DAY", re.I)
TITLE = re.compile(r"WAYNE\s*HERALD|NEBRASKA\s*DEM[O0]CRAT|WAYNE\s*REPUBL|WAYNE\s*DEM[O0]CRAT|LOGAN\s*VALLEY|"
                   r"HERALD\s*TRIBUNE|WAYNE\s*REVIEW|WAYNE\s*JOURNAL", re.I)
VOLNO = re.compile(r"\bV[O0]L(?:UME)?\.?\s*([\dIVXLl]{1,6})\b[\s.,]{0,4}N[Oo0][.,]?\s*(\d{1,3})\b", re.I)
DATE2 = re.compile(r"(?P<m>[A-Za-z]{2,4}\s?[A-Za-z]{0,7})[\s.,\"'“”_]{0,4}(?P<d>[\dIl]{1,2})\s*[,.;:]?\s*[\"'“”]?"
                   r"(?P<y>[\dIlO]{4}|[\dIlO]{3})\b")
ANCHOR = re.compile(r"WAYNE|NEBRASKA|NEB\b|HERALD|DEM[O0]CRAT|REPUBLICAN|(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)[A-Z]{0,2}"
                    r"DAY", re.I)


def _digits(s):
    return s.translate(str.maketrans("IlOo", "1100"))


def fuzzy_month(t):
    import difflib
    t = re.sub(r"[^A-Z]", "", t.upper())
    if len(t) < 3:
        return None
    for k, m in enumerate(MONTHS):
        if t == m or (t[:3] == m[:3] and len(t) <= len(m) + 1):
            return k + 1
    best = max(range(12), key=lambda k: difflib.SequenceMatcher(None, t, MONTHS[k]).ratio())
    return best + 1 if difflib.SequenceMatcher(None, t, MONTHS[best]).ratio() >= 0.72 and len(t) >= 4 else None


def find_dates(txt, year):
    out = []
    for m in DATE2.finditer(txt):
        mon = fuzzy_month(m.group("m"))
        if not mon:
            continue
        try:
            day = int(_digits(m.group("d"))); yd = _digits(m.group("y")); yr = int(yd)
        except ValueError:
            continue
        if abs(yr - year) > 1:
            cand = [y for y in (year, year + 1, year - 1) if str(y)[-1] == yd[-1]]
            if not cand:
                continue
            yr = cand[0]
        try:
            out.append((dt.date(yr, mon, day), m.start()))
        except ValueError:
            continue
    return out


def page_signals(d, year):
    """masthead / dateline / vol-no (front page) and dates read in the top 14% of a page"""
    if not d:
        return dict(front=False, why="", dates=[])
    H = d["H"]
    top = sorted([l for l in d["lines"] if l[3] < 0.14 * H], key=lambda l: (l[1], l[0]))
    ttxt = " ".join(l[6] for l in top)
    bigtitle = any(TITLE.search(l[6]) and (l[3] - l[1]) > 0.02 * H for l in top)
    dateline = bool(re.search(r"WAYNE,?\s*\W?\s*(WAYNE\s+COUNTY,?\s*)?N\s?E\s?B[A-Z.]{0,7},?\s*\W{0,2}\w{0,8}DAY", ttxt, re.I))
    vol = VOLNO.search(ttxt)
    why = ",".join(x for x, f in (("masthead", bigtitle), ("dateline", dateline), ("vol/no", bool(vol))) if f)
    dates = []
    for l in top:
        if not (l[1] < 0.07 * H or ANCHOR.search(l[6])):
            continue
        for dd, pos in find_dates(l[6], year):
            dates.append(dd)
    return dict(front=bool(why), why=why, dates=dates)


def pub_weekdays(rows):
    """usual publication weekday per (title, year) from the dated file names (mode)"""
    c = collections.defaultdict(collections.Counter)
    for r in rows:
        d = name_date(r["hf_path"])
        if d:
            c[(r["title"], d.year)][d.weekday()] += 1
    out = {}
    for (t, y), cc in c.items():
        out[(t, y)] = cc.most_common(1)[0][0]
    return out


def name_date(hf_path):
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", Path(hf_path).stem)
    if not m:
        return None
    try:
        return dt.date(*map(int, m.groups()))
    except ValueError:
        return None


def snap(dd, wd):
    off = (dd.weekday() - wd + 3) % 7 - 3
    return dd - dt.timedelta(days=off), off == 0


def best_read(dates, wd, near=None, maxdiff=None):
    """the most-read date (snapped to the weekday) among dates read on a page set; near/maxdiff restrict to a window"""
    v = collections.Counter()
    for dd in dates:
        sd, exact = snap(dd, wd)
        if near and abs((sd - near).days) > maxdiff:
            continue
        v[sd] += 2 if exact else 1
    return v.most_common(1)[0] if v else (None, 0)


def issue_single(r, pages, wd):
    """one PDF = one issue (the normal case): the file name's date, checked against the dates read on page 1 / the
    running heads"""
    key = key_of(r["hf_path"]); n = int(r["pages"])
    nd = name_date(r["hf_path"])
    year = nd.year if nd else int(Path(r["hf_path"]).parts[2])
    sig = {k: page_signals(pages.get(k), year) for k in range(1, n + 1)}
    dates = [d for k in sig for d in sig[k]["dates"]]
    ev = []
    if sig[1]["front"]:
        ev.append("p1 front:" + sig[1]["why"])
    rd, v = best_read(dates, wd, nd, 10) if nd else best_read(dates, wd)
    if rd:
        ev.append(f"read {rd} (votes {v})")
    if nd:
        if rd == nd:
            conf = "high"
        elif nd.weekday() == wd:
            conf = "medium"
        else:
            conf = "low"
        if rd and rd != nd and v >= 2:
            ev.append(f"FILE NAME {nd} DIFFERS FROM READ DATE {rd}")
        if nd.weekday() != wd:
            ev.append(f"file-name date on a {nd.strftime('%A')}, usual day {calendar.day_name[wd]}")
        return [dict(file=key, first_page=1, last_page=n, issue_date=nd.isoformat(), date_source="file name",
                     date_confidence=conf, read_date=rd.isoformat() if rd else "", evidence="; ".join(ev))]
    if rd:
        return [dict(file=key, first_page=1, last_page=n, issue_date=rd.isoformat(), date_source="read",
                     date_confidence="high" if v >= 2 else "medium", read_date=rd.isoformat(), evidence="; ".join(ev))]
    return [dict(file=key, first_page=1, last_page=n, issue_date="", date_source="", date_confidence="none",
                 evidence="; ".join(ev) or "no date in the file name or read")]


def issue_bundle(r, pages, wd, month=None, typical=8):
    """a file holding several issues (Wayne Republican 1903 monthly files and a few odd ones): split at front pages
    (masthead, dateline, VOL./NO.), dates by vote of the dates read on each issue's pages, gaps filled from the month's
    publication days in order"""
    key = key_of(r["hf_path"]); n = int(r["pages"])
    year = int(Path(r["hf_path"]).parts[2]) if not month else month[0]
    sig = {k: page_signals(pages.get(k), year) for k in range(1, n + 1)}
    front = [k for k in range(1, n + 1) if sig[k]["front"]]
    starts = [1]
    for k in front:
        if k - starts[-1] >= 4:
            starts.append(k)
    segs = [[s, (starts[i + 1] - 1) if i + 1 < len(starts) else n] for i, s in enumerate(starts)]
    out = []
    for a0, b0 in segs:      # an over-long segment (fronts not read): split into issues of the usual length
        L = b0 - a0 + 1
        parts = max(1, round(L / typical)) if L > 1.6 * typical else 1
        for j in range(parts):
            out.append([a0 + round(j * L / parts), a0 + round((j + 1) * L / parts) - 1, parts > 1])
    exp = []
    if month:
        exp = [dt.date(month[0], month[1], d) for d in range(1, calendar.monthrange(*month)[1] + 1)
               if dt.date(month[0], month[1], d).weekday() == wd]
    res = []
    for a0, b0, split in out:
        ds = [d for k in range(a0, b0 + 1) for d in sig[k]["dates"]]
        rd, v = best_read(ds, wd)
        if exp and rd and rd not in exp and abs((rd - exp[0]).days) > 40:
            rd, v = None, 0
        ev = [f"pages {a0}-{b0}"] + (["front:" + sig[a0]["why"]] if sig[a0]["front"] else []) + \
             ([f"read {rd} (votes {v})"] if rd else []) + (["split evenly"] if split else [])
        res.append(dict(file=key, first_page=a0, last_page=b0, issue_date=rd.isoformat() if rd else "",
                        date_source="read" if rd else "", date_confidence=("high" if v >= 2 else "medium") if rd else "none",
                        read_date=rd.isoformat() if rd else "", evidence=ev))
    used = {x["issue_date"] for x in res if x["issue_date"]}
    for i, x in enumerate(res):      # same date twice: keep the stronger
        for y in res[i + 1:]:
            if x["issue_date"] and x["issue_date"] == y["issue_date"]:
                y["evidence"].append("date also read for an earlier issue: dropped")
                y["issue_date"], y["date_source"], y["date_confidence"] = "", "", "none"
    used = {x["issue_date"] for x in res if x["issue_date"]}
    if exp:
        free = [d for d in exp if d.isoformat() not in used]
        und = [x for x in res if not x["issue_date"]]
        if und and len(free) == len(und):
            okord = True
            for x, d in zip(und, free):
                x["issue_date"], x["date_source"], x["date_confidence"] = d.isoformat(), "calendar", "medium"
                x["evidence"].append("month's free publication days in order, count matches")
        elif und:
            for x, d in zip(und, free):
                x["issue_date"], x["date_source"], x["date_confidence"] = d.isoformat(), "calendar", "low"
                x["evidence"].append(f"calendar order ({len(und)} issues for {len(free)} free dates)")
    for x in res:
        x["evidence"] = "; ".join(x["evidence"])
    return res


def cmd_issues(a):
    rows = file_rows()
    wds = pub_weekdays(rows)
    out = []
    byk = {key_of(r["hf_path"]): r for r in rows}
    seen_keys = set()

    def todo():
        for key, pages in iter_files(a.work):
            if key in byk and key not in seen_keys:
                seen_keys.add(key)
                yield byk[key], pages
        for key, r in byk.items():
            if key not in seen_keys:
                yield r, {}

    for r, pages in todo():
        key = key_of(r["hf_path"]); stem = Path(r["hf_path"]).stem
        year = int(Path(r["hf_path"]).parts[2])
        wd = wds.get((r["title"], year), wds.get((r["title"], year - 1), 3))
        m = re.fullmatch(r"(\d{4})-(\d{2})", stem)
        m2 = re.fullmatch(r"(\d{1,2})-(\d{4})", stem)
        if m and not name_date(r["hf_path"]):       # monthly bundle (Wayne Republican 1903)
            rs = issue_bundle(r, pages, wd, (int(m.group(1)), int(m.group(2))))
        elif m2 and 1870 <= int(m2.group(2)) <= 1922:   # "1-1909.pdf": a month's issues in one file
            wd = wds.get((r["title"], int(m2.group(2))), wd)
            rs = issue_bundle(r, pages, wd, (int(m2.group(2)), int(m2.group(1))))
        elif name_date(r["hf_path"]) or int(r["pages"]) <= 16 or re.search(r"[A-Za-z]{4}", stem):
            rs = issue_single(r, pages, wd)
        else:                                       # odd names with many pages: split by front pages
            rs = issue_bundle(r, pages, wd, typical=16 if year >= 1910 else 8)
        for x in rs:
            x.update(title=r["title"], pages=x["last_page"] - x["first_page"] + 1, hf_path=r["hf_path"],
                     ocr_pages=sum(1 for k in range(x["first_page"], x["last_page"] + 1) if k in pages))
            if not name_date(r["hf_path"]):
                x["evidence"] = (f"odd file name {stem}.pdf; " + x["evidence"])
        out += rs
    seen = collections.defaultdict(list)
    for x in out:
        if x["issue_date"]:
            seen[(x["title"], x["issue_date"])].append(x)
    for k, xs in seen.items():
        if len(xs) > 1:
            for x in xs:
                oth = [f"{y['file']} p{y['first_page']}-{y['last_page']}" for y in xs if y is not x]
                x["evidence"] = f"SAME DATE ALSO: {', '.join(oth)}; " + x["evidence"]
    OUT.mkdir(parents=True, exist_ok=True)
    cols = ["title", "issue_date", "file", "first_page", "last_page", "pages", "date_source", "date_confidence",
            "read_date", "ocr_pages", "hf_path", "evidence"]
    with open(OUT / "issues.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore"); w.writeheader()
        w.writerows(sorted(out, key=lambda x: (x["title"], x["issue_date"] or "9999", x["file"], x["first_page"])))
    c = collections.Counter((x["title"], x["date_confidence"]) for x in out)
    print(f"{len(out)} issues")
    for k in sorted(c):
        print(k, c[k])


# ---------------------------------------------------------------------------------------------------- locate
STRONG = re.compile(r"\bWa[yv]n[eo]\s*[-.,]?\s*Mark[eéc][tf]s?\b|^\W{0,3}Mark[eéc][tf]s?[,.]?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|"
                    r"Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*\d|\bmark[eéc][tf]s?\s*(are\s+|for\s+)?to-?day\b|\b(local|home)\s+mark[ec][tf]s?\b|"
                    r"\bmark[ec][tf]s?\s+(at|in)\s+Wa[yv]ne\b|\bWa[yv]ne\s+(prices|quotations)\b", re.I)
HEADER = re.compile(STRONG.pattern + r"|^\W{0,3}(the\s+)?mark[ec][tf]s?\W{0,3}$|\bmark[ec]ts?\s+corrected\b|"
                    r"\bproduce\s+mark[ec]t\b|\bmark[ec]t\s+report\b|\bprices\s+paid\b|\bgrain\s+(and|&)\s+(live\s*)?stock\b",
                    re.I)
COMS = (r"wheat|whea|corn|c[o0]rn|oats|[o0]ats|rye|barley|flax|hogs|h[o0]gs|cattle|steers|cows|butter|eggs|potatoes|"
        r"potat[o0]es|hay|chickens|hens|springs|springers|roosters|cream|butterfat|butter\s*fat|cockerels|turkeys|ducks|"
        r"geese|beans|onions|lard|hides|fat\s+cows|stock\s+hogs|fat\s+hogs|poultry|old\s+roosters|stags")
COM_RE = re.compile(r"^\W{0,3}(?:no\.?\s*\d\s+)?(" + COMS + r")\b", re.I)
NUM_RE = re.compile(r"\d")
DIST = re.compile(r"cash\s+quotations|closing\s+prices|chicago|kansas\s+city|[o0]maha|st\.?\s+l[o0]uis|new\s+y[o0]rk|"
                  r"minneap|duluth|liverp[o0]ol|receipts|sioux\s+city|denver|live\s*stock\s+market|board\s+of\s+trade|"
                  r"\bfutures\b|\brange\s+of\s+prices|\bbulk\s+of\s+sales|\bbeeves\b|\bnative\s+steers|cincinnati|detroit|"
                  r"milwaukee|buffalo|toledo|telegraphic|st\.?\s*paul|peoria|boston|philadelphia|baltimore", re.I)
GROCERY = re.compile(r"\bsugar\b|\bcoffee\b|\btea\b|\bsoap\b|\bcrackers\b|\bsalmon\b|\bprunes\b|\braisins\b|\bcalico\b|"
                     r"\bshoes\b|\blbs?\.?\s+for\b|\bpkgs?\b|\bcans?\b|\bper\s+can\b|\bbars?\s+for\b|\bsale\b|\bgrocer", re.I)


def com_line(l):
    return bool(COM_RE.search(l[6]) and NUM_RE.search(l[6]))


def column_lines(L, x0, x1, y, H, maxh):
    """lines below y in the column x0..x1; a line OCR merged with the next column counts when it starts in this one"""
    w = x1 - x0
    return [l for l in L if y - 5 <= l[1] < y + maxh * H
            and ((min(l[2], x1) - max(l[0], x0) > 0.5 * min(w, l[2] - l[0]) and (l[2] - l[0]) < 1.6 * w)
                 or (x0 - 0.15 * w <= l[0] <= x0 + 0.3 * w))]


OTHER_TOWN = re.compile(r"wakefield|winside|carroll|hoskins|sholes|altona|norfolk|laurel|randolph|pender|emerson|"
                        r"concord|dixon|wisner|pilger|stanton|belden|coleridge|hartington|bloomfield|wynot|allen\b", re.I)
STATS = re.compile(r"per\s*cent|advanced|bushels\s+per|acres|production|\bcrop\s+of|census|average\s+price|"
                   r"farm\s+value|exports?\b|imports?\b|figures|democrat(ic)?\s+rule|republican\s+rule|tariff|free\s+trade|"
                   r"protection|prices\s+under|\b1896\b.{0,20}\b1900\b", re.I)
ADS = re.compile(r"\bcwt\b|tankage|oil\s*meal|\bshorts\b|\bbran\b|screenings|cash\s+for|bring\s+us|delivered|"
                 r"\bfeed\b|we\s+pay|will\s+pay|highest\s+market", re.I)


RETRO_LINE = re.compile(r"^\W*([A-Za-z]+[\s-]+){0,3}years\s+ag[o0]\W*$|"
                        r"fr[o0]m\W{0,3}(th[eo]\W{0,3})?(files\b|[\"“']?wa[yv][a-z]{1,3}\W{0,3}(h[ea]{1,2}r?l?a?l?d|dem[o0]crat|republican)"
                        r"\W{0,4}\s*(of\s+)?[A-Za-z]{3,10}\b)", re.I)


def retro_above(L, y, x0, x1, H):
    """a "Twenty years ago" / "From the Wayne Herald, <date>" column above (these reprint old market reports)"""
    return any(RETRO_LINE.search(x[6]) for x in L if y - 0.35 * H < x[1] <= y and min(x[2], x1) - max(x[0], x0) > 0)


def heading_ok(l, m, merged=False):
    """a market heading, not the words in a sentence: at the start of its line (or of a piece of a merged line) and
    followed by nothing, punctuation, a date or the list itself ("Wayne markets: Corn, 41 cents; ...")"""
    txt = l[6]
    pre, post = txt[:m.start()], txt[m.end():]
    if not merged and len(re.sub(r"[^A-Za-z]", "", pre)) > 8 and not re.search(r"to-?day'?s?|the$|\W$", pre.strip(), re.I):
        return False
    if re.search(r"\b(the|a|an)\s*$", pre, re.I) and not re.search(r"^\W*(the\s+)?$", pre, re.I):
        return False
    p = post.strip()
    if not p or re.fullmatch(r"[\W_\d]*", p):
        return True
    if re.match(r"[\W]{0,3}(" + COMS + r")\b", p, re.I):
        return True
    if re.match(r"\W{0,3}(report|reports|corrected|today|this\s+week|thursday|friday|wednesday|" +
                r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", p, re.I):
        return True
    return False


def page_candidates(d):
    W, H = d["W"], d["H"]
    L = sorted(d["lines"], key=lambda l: (l[1], l[0]))
    cands = []
    hs = sorted(l[3] - l[1] for l in L) or [1]
    mh = hs[len(hs) // 2]                       # median line height on the page

    def column_after(x0, x1, y, maxh=0.25):
        out, lasty, miss = [], y, 0
        for l in column_lines(L, x0, x1, y, H, maxh):
            if COM_RE.search(l[6]):
                if l[1] - lasty > 0.04 * H:
                    break
                out.append(l); lasty = l[3]; miss = 0
            elif out:
                miss += 1
                if miss >= 3 or l[1] - lasty > 0.02 * H:
                    break
        return out

    for i, l in enumerate(L):
        m = HEADER.search(l[6])
        if not m:
            continue
        hx0, hx1 = l[0], l[2]
        if hx1 - hx0 > 0.2 * W:      # a line merged across columns: place the header by its character position
            nch = max(1, len(l[6]))
            hx0, hx1 = l[0] + (hx1 - hx0) * m.start() / nch, l[0] + (hx1 - hx0) * m.end() / nch
        cw = max(hx1 - hx0, 0.12 * W)
        cx = (hx0 + hx1) / 2
        x0, x1 = max(0, cx - cw * 0.75), min(W, cx + cw * 0.75)
        if not heading_ok(l, m, merged=l[2] - l[0] > 0.2 * W):
            continue
        lh = l[3] - l[1]
        prev = [x for x in L if l[1] - 2.2 * lh < x[3] <= l[1] + 3 and min(x[2], l[2]) - max(x[0], l[0]) > 0.3 * (l[2] - l[0])]
        if prev and re.search(r"\b(the|a|an|on|of|in|to|at|for|and|from|our|this|that)\s*$", prev[-1][6], re.I) \
                and l[2] - l[0] < 0.2 * W:
            continue                 # the words end a sentence that runs from the line above ("... put on the / Wayne Market.")
        near = [x for x in L if abs(x[1] - l[1]) < 0.012 * H and min(x[2], x1) - max(x[0], x0) > 0.5 * (x[2] - x[0])]
        ntxt = " ".join(x[6] for x in near)
        if retro_above(L, l[1], x0, x1, H):
            continue                 # "Twenty years ago" / "From the Wayne Herald, <old date>" columns reprint old reports
        if DIST.search(ntxt) or OTHER_TOWN.search(l[6]) or re.search(r"quote\s+you|we\s+pay|will\s+pay", l[6], re.I):
            continue
        below = " ".join(x[6] for x in column_lines(L, x0, x1, l[3], H, 0.05))
        if not STRONG.search(l[6]) and DIST.search(below):
            continue                 # "THE MARKETS." over a Sioux City or Omaha wire report
        rows = column_after(x0, x1, l[3])
        rtxt = " ".join(r[6] for r in rows)
        if DIST.search(rtxt) or len(GROCERY.findall(rtxt)) >= 2 or STATS.search(rtxt):
            continue
        coms = {re.sub(r"[^a-z]", "", COM_RE.search(r[6]).group(1).lower()) for r in rows}
        post = l[6][m.end():]
        if re.match(r"\W{0,3}(" + COMS + r")\b", post, re.I):      # list in prose after the heading
            para = post + " " + " ".join(x[6] for x in column_lines(L, l[0], l[2], l[3], H, 0.03)[:4])
            coms |= {re.sub(r"[^a-z]", "", c.lower()) for c in re.findall(r"\b(" + COMS + r")\b", para, re.I)}
            rows = rows or [x for x in column_lines(L, l[0], l[2], l[3], H, 0.03)[:4]]
        strong = bool(STRONG.search(l[6]))
        if not strong:   # "THE MARKETS. / Following are the markets quotations at Wayne today:" (Republican 1902)
            intro = " ".join(x[6] for x in column_lines(L, x0, x1, l[3], H, 0.03)[:3])
            strong = bool(re.search(r"\b(at|in)\s+Wa[yv]n[eo]\b|Wa[yv]n[eo]\s+to-?day|our\s+(local\s+)?(merchants|dealers)",
                                    intro, re.I))
        if rows:
            box = [min([hx0] + [r[0] for r in rows]), l[1],
                   max([hx1] + [min(r[2], x1 + 0.3 * cw) for r in rows]), max(r[3] for r in rows)]
        else:
            box = [x0, l[1], x1, min(H, l[3] + 0.12 * H)]
        score = (6 if strong else 2) + len(coms) + min(3, sum(1 for r in rows if NUM_RE.search(r[6])) // 2)
        cands.append(dict(bbox=[int(v) for v in box], header_text=l[6][:80].strip(), score=score, ncom=len(coms),
                          strong=strong, hratio=round((l[3] - l[1]) / max(1, mh), 2)))
    used = set()
    for i, l in enumerate(L):            # header-less clusters of commodity-price lines in one column
        if i in used or not com_line(l):
            continue
        rows = [l]; lasty = l[3]
        for j in range(i + 1, len(L)):
            m2 = L[j]
            if m2[1] - lasty > 0.03 * H:
                break
            if min(m2[2], l[2]) - max(m2[0], l[0]) > 0.3 * (l[2] - l[0]) and com_line(m2):
                rows.append(m2); used.add(j); lasty = m2[3]
        coms = {re.sub(r"[^a-z]", "", COM_RE.search(r[6]).group(1).lower()) for r in rows}
        if len(coms) < 4:
            continue
        y0 = rows[0][1]
        cx0 = min(r[0] for r in rows)
        narrow = [r[2] - r[0] for r in rows if r[2] - r[0] < 0.25 * W]
        cx1 = cx0 + (max(narrow) if narrow else 0.2 * W)
        ctx = " ".join(x[6] for x in L if y0 - 0.06 * H < x[1] < rows[-1][3] + 0.03 * H
                       and min(x[2], cx1) - max(x[0], cx0) > 0)
        if DIST.search(ctx) or len(GROCERY.findall(ctx)) >= 2 or STATS.search(ctx) or OTHER_TOWN.search(ctx) \
                or ADS.search(ctx) or retro_above(L, y0, cx0, cx1, H):
            continue
        box = [cx0, y0, cx1, max(r[3] for r in rows)]
        cands.append(dict(bbox=box, header_text="", score=len(coms), ncom=len(coms), strong=False))
    return cands


def listlike(l):
    t = l[6]
    return bool(COM_RE.search(t) or re.search(COMS, t, re.I) or (re.search(r"\d", t) and len(t) < 45)
                or l[5] < 50 or len(re.sub(r"[^A-Za-z]", "", t)) < 0.4 * len(t))


def extend_box(d, box):
    """extend a located box down to the end of its list. List lines (a commodity, a figure, dot leaders, low OCR
    confidence) extend it; the list ends where the next other text in the column starts (a heading, prose, an ad). The
    OCR often drops dotted price lines altogether, so a blank stretch below the box is taken in up to that next text
    (at most 15% of the page; 10% when nothing follows)."""
    W, H = d["W"], d["H"]
    x0, y0, x1, y1 = box
    L = sorted(d["lines"], key=lambda l: (l[1], l[0]))
    nxt = None
    for l in column_lines(L, x0, x1, y1 - 3, H, 0.3):
        if l[1] < y1 - 3:
            continue
        if listlike(l) and l[1] - y1 < 0.06 * H:
            y1 = l[3]
            if l[2] - l[0] < 1.3 * (x1 - x0):
                x0, x1 = min(x0, l[0]), max(x1, l[2])
            continue
        nxt = l
        break
    if nxt is not None:
        y1 = max(y1, min(nxt[1] - 0.003 * H, y1 + 0.15 * H))
    else:
        y1 = min(H, y1 + 0.10 * H)
    return [x0, y0, x1, y1]


def accept(best, year):
    h = re.sub(r"[^A-Za-z ]", "", best["header_text"]).strip()
    if best["strong"] and best["ncom"] >= 1:
        return "heading"
    # a heading with no list read under it: only the usual forms; a bare "Wayne Market" in upper and lower case is the
    # name of a meat market in its advertisements (Democrat 1913-14, spot check 1913-10-16)
    if best["strong"] and len(h) <= 34 and ROWLESS.search(best["header_text"]) and re.search(r"[A-Z]{2}|^\W*[A-Z]", h) \
            and not (re.fullmatch(r"\W*(the\s+)?wayne\s+market\W*", best["header_text"], re.I)
                     and not re.search(r"WAYNE\s+MARKET", best["header_text"])):
        return "heading, rows not read"      # the heading alone on its line ("WAYNE MARKET REPORT"), rows not read
    if best["header_text"] and best["ncom"] >= 3:
        return "weak heading + commodities"
    if not best["header_text"] and best["ncom"] >= MIN_CLUSTER:
        return "cluster"
    return None


MIN_CLUSTER = 5
ROWLESS = re.compile(r"^\W{0,8}(the\s+)?(wa[yv]ne|local|home)\W{0,3}\s*mark[eéc][tf]s?(\W{0,3}\s*reports?)?\W*$|"
                     r"^\W{0,8}(wa[yv]ne\s+)?mark[eéc][tf]s?[,.]?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", re.I)


def usual_place(pages, a, b):
    """Nebraska Democrat 1912-22: "WAYNE MARKET REPORT" stood on the editorial page directly under the masthead box
    with the subscription rates ("One Year ... $1.50 / Six Months ... .75"). The OCR often misses the heading and the
    dotted price lines; when nothing else was found, take the column under the subscription rates (17% of the page)."""
    for p in range(a + 1, b + 1):           # never the front page
        d = pages.get(p)
        if not d:
            continue
        W, H = d["W"], d["H"]
        for l in d["lines"]:
            if l[1] < 0.3 * H and l[0] < 0.3 * W and re.search(r"six\s+m[o0]nths|one\s+year\W", l[6], re.I) \
                    and re.search(r"\d", l[6]):
                below = [x for x in d["lines"] if l[3] < x[1] < l[3] + 0.03 * H and abs(x[0] - l[0]) < 0.05 * W]
                if any(re.search(r"m[o0]nths|single|cop", x[6], re.I) for x in below):
                    continue          # the first of the two rate lines: use the second
                x0 = max(0, l[0] - 0.01 * W)
                box = [x0, l[3], x0 + 0.21 * W, l[3] + 0.17 * H]
                txt = " ".join(x[6] for x in d["lines"] if box[1] < x[1] < box[3] and box[0] - 5 < x[0] < box[2])
                if not re.search(r"follow|quoted|going\s+to|press|\b(" + COMS + r")\b", txt, re.I) or \
                        len(re.findall(r"\bfund\b|salary|\broad\b|claims?\b|warrant|teachers?|district|county", txt, re.I)) >= 2:
                    continue          # rates in a legal notice or a school report, not the masthead box
                return dict(bbox=[int(x0), int(l[3] + 0.003 * H), int(min(W, x0 + 0.21 * W)), int(min(H, l[3] + 0.17 * H))],
                            header_text="", score=0, ncom=0, strong=False, page=p)
    return None


def cmd_locate(a):
    iss = list(csv.DictReader(open(OUT / "issues.csv")))
    byf = collections.defaultdict(list)
    for o in iss:
        byf[o["file"]].append(o)
    out = []
    for key, pages in iter_files(a.work):
        for o in byf.get(key, []):
            best = None
            for p in range(int(o["first_page"]), int(o["last_page"]) + 1):
                if p not in pages:
                    continue
                d = pages[p]
                for c in page_candidates(d):
                    c = dict(c, page=p)
                    if best is None or c["score"] > best["score"]:
                        best = c
            why = accept(best, int(o["file"].split("/")[1])) if best else None
            if not why and o["file"].startswith("nebraska_democrat/") and int(o["file"].split("/")[1]) >= 1912:
                u = usual_place(pages, int(o["first_page"]), int(o["last_page"]))
                if u:
                    best, why = u, "usual place"
            if not why:
                continue
            if o["file"].startswith("wayne_herald/") and int(o["file"].split("/")[1]) >= 1911 and \
                    re.match(r"\W{0,3}local\s+market\s*[:;!]", best["header_text"], re.I):
                continue             # Herald 1911-15: "Local market: Wheat, 48 cents; ..." in prose is the reprint column
                                     # "From the Wayne Herald, <1890s date>" (spot checks 1913-09-25, 1914-03-12)
            hy = re.search(r"\b(1[89]\d\d)\b", best["header_text"])
            iy = int((o["issue_date"] or o["file"].split("/")[1])[:4])
            if hy and int(hy.group(1)) < iy - 1:
                continue             # "Markets, July 26, 1896" in a 1921 issue: a reprint from the files
            d = pages[best["page"]]; W, H = d["W"], d["H"]
            b = best["bbox"]; e = b if why == "usual place" else extend_box(d, b)
            f = lambda bb: " ".join(f"{v:.4f}" for v in (bb[0] / W, bb[1] / H, bb[2] / W, bb[3] / H))
            out.append(dict(title=o["title"], issue_date=o["issue_date"], file=o["file"], page=best["page"], bbox=f(b),
                            ext_bbox=f(e), header_text=best["header_text"], score=best["score"],
                            n_commodities=best["ncom"], rule=why, date_confidence=o["date_confidence"]))
    cols = ["title", "issue_date", "file", "page", "bbox", "ext_bbox", "header_text", "score", "n_commodities", "rule",
            "date_confidence"]
    with open(OUT / "market_locs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(out)
    by = collections.Counter((o["title"], o["file"].split("/")[1]) for o in iss)
    got = collections.Counter((o["title"], o["file"].split("/")[1]) for o in out)
    print(f"{len(out)} of {len(iss)} issues with a located column;", dict(collections.Counter(o["rule"] for o in out)))
    for k in sorted(by):
        print(k[0][:22], k[1], got[k], "/", by[k])


# ---------------------------------------------------------------------------------------------------- crops
MARGIN = (0.03, 0.02, 0.03, 0.03)     # left, top, right, bottom (page fractions), added to the extended box


def crop_box(bbox, header=True):
    x0, y0, x1, y1 = map(float, bbox.split())
    top = MARGIN[1] if header else MARGIN[1] + 0.03
    return (max(0.0, x0 - MARGIN[0]), max(0.0, y0 - top), min(1.0, x1 + MARGIN[2]), min(1.0, y1 + MARGIN[3]))


def render_crop(pdf, page, box, out_png, dpi=300):
    info = subprocess.run(["pdfinfo", "-f", str(page), "-l", str(page), str(pdf)], capture_output=True, text=True).stdout
    m = re.search(rf"Page\s+{page} size:\s+([\d.]+) x ([\d.]+)", info) or re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    PW, PH = float(m.group(1)) / 72 * dpi, float(m.group(2)) / 72 * dpi
    x, y = int(box[0] * PW), int(box[1] * PH)
    w, h = int((box[2] - box[0]) * PW), int((box[3] - box[1]) * PH)
    subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-x", str(x), "-y", str(y),
                    "-W", str(w), "-H", str(h), "-png", "-gray", "-singlefile", str(pdf), str(out_png)[:-4]], check=True)
    return w, h


def crop_name(r, names):
    t = r["file"].split("/")[0]
    k = f"{t}/{r['issue_date']}_p{int(r['page'])}"
    stem = r["file"].split("/")[-1]
    return f"wayne/market_crops/{k}.png" if r["issue_date"] and names[k] == 1 else \
        f"wayne/market_crops/{t}/{r['issue_date'] or 'undated'}_{stem}_p{int(r['page'])}.png"


def cmd_crops(a):
    from huggingface_hub import HfApi, hf_hub_download
    from PIL import Image
    api = HfApi()
    work = Path(a.work); cd = work / "crops"; (cd / "wayne/market_crops").mkdir(parents=True, exist_ok=True)
    locs = list(csv.DictReader(open(OUT / "market_locs.csv")))
    names = collections.Counter(f"{r['file'].split('/')[0]}/{r['issue_date']}_p{int(r['page'])}" for r in locs)
    byf = collections.defaultdict(list)
    for r in locs:
        byf[r["file"]].append(r)
    rows = []
    for key in sorted(byf):
        pdf = None
        for r in byf[key]:
            path = crop_name(r, names); box = crop_box(r["ext_bbox"], bool(r["header_text"]))
            png = cd / path; png.parent.mkdir(parents=True, exist_ok=True)
            if not png.exists():
                if pdf is None:
                    pdf = Path(hf_hub_download(REPO, f"wayne/{key}.pdf", repo_type="dataset", local_dir=str(work / "dl")))
                render_crop(pdf, int(r["page"]), box, png)
            w, h = Image.open(png).size
            b = png.read_bytes()
            rows.append(dict(title=r["title"], issue_date=r["issue_date"], file=key, page=r["page"], loc_bbox=r["bbox"],
                             ext_bbox=r["ext_bbox"], crop_bbox=" ".join(f"{v:.4f}" for v in box), width_px=w,
                             height_px=h, dpi=300, bytes=len(b), sha256=hashlib.sha256(b).hexdigest(), crop_path=path,
                             header_text=r["header_text"], rule=r["rule"], date_confidence=r["date_confidence"]))
        if pdf is not None:
            pdf.unlink()
    keep = {r["crop_path"] for r in rows}
    for f in (cd / "wayne/market_crops").rglob("*.png"):
        if str(f.relative_to(cd)) not in keep:
            f.unlink()
    rows.sort(key=lambda r: (r["title"], r["issue_date"] or "9999", r["file"], int(r["page"])))
    cols = ["title", "issue_date", "file", "page", "loc_bbox", "ext_bbox", "crop_bbox", "width_px", "height_px", "dpi",
            "bytes", "sha256", "crop_path", "header_text", "rule", "date_confidence"]
    with open(OUT / "market_crops.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(rows)
    shutil.rmtree(work / "dl", ignore_errors=True)
    if not a.no_upload:
        from huggingface_hub import CommitOperationDelete
        remote = {f for f in api.list_repo_files(REPO, repo_type="dataset") if f.startswith("wayne/market_crops/")}
        stale = sorted(remote - keep)
        for k in range(10):
            try:
                api.upload_folder(folder_path=str(cd), repo_id=REPO, repo_type="dataset",
                                  allow_patterns=["wayne/market_crops/**"], commit_message=f"wayne market crops ({len(rows)})")
                if stale:
                    api.create_commit(REPO, repo_type="dataset", operations=[CommitOperationDelete(p) for p in stale],
                                      commit_message="wayne market crops: remove stale")
                break
            except Exception as e:
                print(f"upload retry {k}: {str(e)[:200]}", flush=True); time.sleep(min(900, 30 * 2 ** k))
    print(f"{len(rows)} crops in the manifest; {sum(r['bytes'] for r in rows) / 1e6:.1f} MB")


def cmd_view(a):
    """render located crops locally only (spot checks): --key 'title_slug/date' ..., or --file KEY --page N --bbox"""
    from huggingface_hub import hf_hub_download
    work = Path(a.work); vd = work / "view"; vd.mkdir(parents=True, exist_ok=True)
    locs = []
    if a.key:
        allr = list(csv.DictReader(open(OUT / "market_locs.csv")))
        locs = [r for r in allr if f"{r['file'].split('/')[0]}/{r['issue_date']}" in a.key]
    if a.file:
        locs.append(dict(file=a.file, page=a.page, ext_bbox=a.bbox or "0 0 1 1", issue_date="x", header_text="h"))
    for r in locs:
        pdf = Path(hf_hub_download(REPO, f"wayne/{r['file']}.pdf", repo_type="dataset", local_dir=str(work / "dl")))
        box = crop_box(r["ext_bbox"], bool(r["header_text"])) if not a.file else tuple(map(float, r["ext_bbox"].split()))
        png = vd / f"{r['file'].replace('/', '_')}_p{r['page']}.png"
        render_crop(pdf, int(r["page"]), box, png, dpi=a.dpi)
        print(png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["cache", "issues", "locate", "crops", "view"])
    ap.add_argument("--work", required=True)
    ap.add_argument("--key", nargs="*")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--file"); ap.add_argument("--page"); ap.add_argument("--bbox")
    ap.add_argument("--dpi", type=int, default=150)
    a = ap.parse_args()
    dict(cache=cmd_cache, issues=cmd_issues, locate=cmd_locate, crops=cmd_crops, view=cmd_view)[a.cmd](a)


if __name__ == "__main__":
    main()
