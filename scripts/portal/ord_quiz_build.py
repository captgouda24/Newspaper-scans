#!/usr/bin/env python3
"""Ord Quiz after OCR (notes/ord_quiz.md, steps 2-4): issue split with dates, location of the local market column
("Ord Market Top Prices"), and crops of it.

  cache   download the tesseract hOCR chunks (PRIVATE HF newspaper-scans-data ord_quiz/ocr/) and keep one compact
          line file WORK/lines.jsonl.gz: {file, page, W, H, lines: [[x0, y0, x1, y1, block, conf, text], ...]}
  issues  -> data/portal/ord_quiz/issues_v2.csv (file, first_page, last_page, issue_date, date_confidence, evidence)
  locate  -> data/portal/ord_quiz/market_locs.csv (issue_date, file, page, bbox, header_text, score)
  crops   render each located column from the PDF (300 dpi, generous margins, PNG), upload to the PRIVATE dataset
          under ord_quiz/market_crops/<issue_date>_p<page>.png; manifest data/portal/ord_quiz/market_crops.csv
  view    render one crop locally for a visual check (never uploaded)

Coordinates: bbox = x0,y0,x1,y1 as fractions of the page (the scans are 5400 x 6600 px at 300 ppi).
  nice -n 19 python3 scripts/portal/ord_quiz_build.py cache|issues|locate|crops --work DIR
"""
import argparse, time, calendar, collections, csv, datetime as dt, gzip, html, io, json, os, re, shutil, subprocess, sys, \
    tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "captgouda24/newspaper-scans-data"
OUT = ROOT / "data/portal/ord_quiz"
FILES_CSV = ROOT / "data/sources/ord_quiz_files.csv"

# ---------------------------------------------------------------------------------------------------- cache (hOCR)
LINE = re.compile(r"<span class='(?:ocr_line|ocr_header|ocr_caption|ocr_textfloat)' id='[^']*' "
                  r"title=\"bbox (\d+) (\d+) (\d+) (\d+);[^\"]*\">(.*?)</span>\s*(?=<span class='(?:ocr_line|ocr_header|"
                  r"ocr_caption|ocr_textfloat)'|</p>)", re.S)
WORD = re.compile(r"<span class='ocrx_word' id='[^']*' title='bbox \d+ \d+ \d+ \d+; x_wconf (\d+)'>(.*?)</span>", re.S)
CAREA = re.compile(r"<div class='ocr_carea' id='block_\d+_(\d+)'")
PAGE = re.compile(r"title='image \"[^\"]*\"; bbox 0 0 (\d+) (\d+)")


def parse_hocr(x):
    m = PAGE.search(x)
    W, H = (int(m.group(1)), int(m.group(2))) if m else (5400, 6600)
    lines = []
    # split by carea so each line carries its block number
    parts = re.split(r"(?=<div class='ocr_carea')", x)
    for p in parts:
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


def cmd_cache(a):
    from huggingface_hub import HfApi, hf_hub_download
    work = Path(a.work); work.mkdir(parents=True, exist_ok=True)
    fs = sorted(f for f in HfApi().list_repo_files(REPO, repo_type="dataset") if f.startswith("ord_quiz/ocr/")
                and f.endswith(".tar.gz"))
    out = work / "lines.jsonl.gz"
    have = set()
    if out.exists():
        for l in gzip.open(out, "rt"):
            d = json.loads(l); have.add((d["file"], d["page"]))
    n = 0
    with gzip.open(out, "at") as fh:
        for f in fs:
            stem = re.sub(r"_p\d{4}-\d{4}\.tar\.gz$", "", Path(f).name)
            a0, b0 = map(int, re.search(r"_p(\d{4})-(\d{4})", f).groups())
            if all((stem, k) in have for k in range(a0, b0 + 1)):
                continue
            p = Path(hf_hub_download(REPO, f, repo_type="dataset", local_dir=str(work / "dl")))
            with tarfile.open(p) as tf:
                for mbr in tf.getmembers():
                    if not mbr.name.endswith(".hocr"):
                        continue
                    k = int(mbr.name[1:5])
                    if (stem, k) in have:
                        continue
                    W, H, lines = parse_hocr(tf.extractfile(mbr).read().decode("utf-8", "replace"))
                    fh.write(json.dumps({"file": stem, "page": k, "W": W, "H": H, "lines": lines}) + "\n")
                    have.add((stem, k)); n += 1
            p.unlink()
    shutil.rmtree(work / "dl", ignore_errors=True)
    print(f"{len(fs)} chunks on HF; {n} pages added; {len(have)} pages cached")


def load_pages(work):
    P = collections.defaultdict(dict)
    for l in gzip.open(Path(work) / "lines.jsonl.gz", "rt"):
        d = json.loads(l); P[d["file"]][d["page"]] = d
    return P


def file_rows():
    return [r for r in csv.DictReader(open(FILES_CSV)) if r["http_status"] == "200"]




# ---------------------------------------------------------------------------------------------------- issues
MONTHS = "JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split()
MON_RE = r"(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]{0,7}"
DATE_RE = re.compile(MON_RE + r"\.?[\s.,]{0,3}(\d{1,2}|[\dIlOo]{1,2})[\s.,]{1,4}(1[89][\dOoIl]{2})", re.I)
WDAY_RE = re.compile(r"(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)[A-Z]{0,2}DAY", re.I)
MASTHEAD = re.compile(r"[EK]s[a-z]{0,3}bl[a-z]{0,3}shed\s+(A\w{1,4}\W{0,4}\d{1,2}\W{0,3})?[1il]8[8S]|"
                      r"\bOrd,?\s+Valley\W{0,3}\s*Cou", re.I)
TITLE = re.compile(r"[O0Q]RD\s*QU[I1l]Z", re.I)
VOLNO = re.compile(r"\bVOL(?:UME)?\.?\s*([\dIVXLl]{1,6})\b[\s.,]{0,4}N[Oo0][.,]?\s*(\d{1,3})\b", re.I)
SECTION = re.compile(r"SECTION\s+(ONE|TWO|THREE)", re.I)
PAGEHDR = re.compile(r"PAGE\s+(TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|ELEVEN|TWELVE|\d{1,2})\b", re.I)


def _digits(s):
    return s.translate(str.maketrans("IlOo", "1100"))


def pub_weekday(year):
    return 4 if year <= 1907 else 3          # Friday 1896-1907, Thursday from 1908 (datelines; notes/ord_quiz.md)


def pub_dates(year, month):
    wd = pub_weekday(year)
    ms = range(1, 13) if month == "year" else [int(month)]
    return [dt.date(year, m, d) for m in ms for d in range(1, calendar.monthrange(year, m)[1] + 1)
            if dt.date(year, m, d).weekday() == wd]


DATE2 = re.compile(r"(?P<m>[A-Za-z]{2,4}\s?[A-Za-z]{0,7})[\s.,\"'“”_]{0,4}(?P<d>[\dIl]{1,2})\s*[,.;:]?\s*[\"'“”]?"
                   r"(?P<y>[\dIlO]{4}|[\dIlO]{3})\b")
ANCHOR = re.compile(r"\bORD\b|QU[I1l]Z|NEBRASKA|(MON|TUES|WEDNES|THURS|FRI|SATUR|SUN)[A-Z]{0,2}DAY|[FP]R[I1]DAY|THURSDAY",
                    re.I)


def fuzzy_month(t):
    import difflib
    t = re.sub(r"[^A-Z]", "", t.upper())
    if len(t) < 3:
        return None
    for k, m in enumerate(MONTHS):
        if t == m or (len(t) >= 3 and t[:3] == m[:3] and len(t) <= len(m) + 1):
            return k + 1
    best = max(range(12), key=lambda k: difflib.SequenceMatcher(None, t, MONTHS[k]).ratio())
    return best + 1 if difflib.SequenceMatcher(None, t, MONTHS[best]).ratio() >= 0.72 and len(t) >= 4 else None


def find_dates(txt, year):
    """dates in a running head or dateline; OCR slips in the year's third digit ("1836", "1607") are forgiven when the
    last digit matches the file's year (or the next/previous one)."""
    out = []
    for m in DATE2.finditer(txt):
        mon = fuzzy_month(m.group("m"))
        if not mon:
            continue
        try:
            day = int(_digits(m.group("d"))); yd = _digits(m.group("y"))
            yr = int(yd)
        except ValueError:
            continue
        if not (abs(yr - year) <= 1):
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
    """Signals from the top of a page: masthead / dateline (front page), running head with the date (inside pages)."""
    H = d["H"]
    top = sorted([l for l in d["lines"] if l[3] < 0.14 * H], key=lambda l: (l[1], l[0]))
    ttxt = " ".join(l[6] for l in top)
    big = max((l[3] - l[1] for l in top), default=0)
    # the title in display type (masthead) vs. the small running head "THE ORD QUIZ, FRIDAY, ..." of inside pages
    bigtitle = any(TITLE.search(l[6]) and (l[3] - l[1]) > 0.025 * H for l in top)
    dateline = bool(re.search(r"\b(ORD|COUNTY|C[o0]unty),?\s*.?\s*N\s?E\s?B\s?R\s?A\s?S\s?K\s?A[,;.]?\s*\W{0,2}\w{0,3}"
                              r"(DAY|IDAY|RIDAY|URSDAY)", ttxt, re.I))
    s = dict(masthead=bool(MASTHEAD.search(ttxt)) or bigtitle, dateline=dateline, volno="", section="", dates=[],
             big=big, top=ttxt[:300])
    m = VOLNO.search(ttxt)
    if m:
        s["volno"] = f"{m.group(1)}/{m.group(2)}"
    m = SECTION.search(ttxt)
    if m:
        s["section"] = m.group(1).upper()
    # dates only from lines at the very top or lines that carry the title / town / weekday (not letter datelines)
    for l in top:
        if not (l[1] < 0.07 * H or ANCHOR.search(l[6])):
            continue
        for dd, pos in find_dates(l[6], year):
            hasw = bool(WDAY_RE.search(l[6][:pos]) or re.search(r"[FP]R[I1]DAY|THURSDAY", l[6][:pos], re.I))
            s["dates"].append((dd, hasw))
    if not s["dates"]:   # a running head split over two OCR lines
        for dd, pos in find_dates(" ".join(l[6] for l in top if l[1] < 0.07 * H), year):
            s["dates"].append((dd, False))
    return s


def snap(dd, year):
    """a parsed date -> the publication date it most likely is (a misread day digit): exact weekday match, else the
    nearest publication day within 3 days."""
    wd = pub_weekday(dd.year)
    off = (dd.weekday() - wd + 3) % 7 - 3
    return dd - dt.timedelta(days=off), off == 0


def split_file(rec, pages):
    """One monthly (or yearly) file -> issues. Boundaries: front pages (masthead, "ORD, NEBRASKA, FRIDAY" dateline,
    VOL./NO., SECTION ONE) and changes of the running-head date; dates: vote of the issue's pages (a date on the
    publication weekday counts 2, one snapped to the nearest publication day 1), then gaps filled from the calendar."""
    year, month, stem = int(rec["year"]), rec["month"], Path(rec["hf_path"]).stem
    n = int(rec["pages"])
    exp = pub_dates(year, month)
    # a monthly file may also hold the first issue of the next month (1920_11 ends with the Dec. 2 issue) or the last of
    # the previous one: running-head dates up to 6 days outside the month are accepted
    expset = set(exp) | ({exp[0] - dt.timedelta(days=7), exp[-1] + dt.timedelta(days=7)} if exp else set())
    sig = {}
    for k in range(1, n + 1):
        d = pages.get(k)
        sig[k] = page_signals(d, year) if d else dict(masthead=False, dateline=False, volno="", section="", dates=[],
                                                      big=0, top="")
    pdate = {}
    for k, s in sig.items():
        best = None
        for dd, hasw in s["dates"]:
            sd, exact = snap(dd, year)
            if sd not in expset or (sd not in exp and not exact):      # outside the month: exact dates only
                continue
            q = 2 if exact else 1
            if best is None or q > best[1]:
                best = (sd, q)
        if best:
            pdate[k] = best
    front = {k for k, s in sig.items() if s["masthead"] or s["dateline"] or s["volno"] or s["section"] == "ONE"}
    nominal = n / max(1, len(exp))
    typical = 8 if year <= 1912 else (12 if year == 1919 else 16)
    per = max(4, min(typical, round(nominal))) if nominal >= 4 else max(1, round(nominal))
    if month == "year":          # whole-year files may be partial (1895): the usual issue length, not pages / 52
        per, nominal = typical, typical
    # walk the pages
    starts, cur_start, cur_date, last_dated = [1], 1, None, None
    for k in range(1, n + 1):
        new = None
        if k in front and k - cur_start >= 3:
            new = k
        elif k in pdate and cur_date and pdate[k][0] != cur_date and (
                pdate[k][1] == 2 or pdate.get(k + 1, (None,))[0] == pdate[k][0]):
            fr = [f for f in front if (last_dated or cur_start) < f <= k]
            new = min(fr) if fr else max((last_dated or cur_start) + 1, min(k, cur_start + per))
        if new and new > cur_start:
            starts.append(new); cur_start = new; cur_date = None; last_dated = None
            for p in range(new, k + 1):
                if p in pdate:
                    cur_date, last_dated = pdate[p][0], p
        if k in pdate and (pdate[k][1] == 2 or cur_date is None):
            cur_date = cur_date if (cur_date and pdate[k][1] == 1) else pdate[k][0]
            last_dated = k
    segs = [[s0, (starts[i + 1] - 1) if i + 1 < len(starts) else n] for i, s0 in enumerate(starts)]

    def mk(a, b, split=False):
        votes = collections.Counter(); ev = []
        for p in range(a, b + 1):
            if p in pdate:
                votes[pdate[p][0]] += pdate[p][1]
                ev.append(f"p{p}:{pdate[p][0]}{'' if pdate[p][1] == 2 else '~'}")
        fs = sig[a]
        fl = [x for x in [("masthead" if fs["masthead"] else ""), ("dateline" if fs["dateline"] else ""),
                          (f"vol/no {fs['volno']}" if fs["volno"] else ""),
                          (f"section {fs['section']}" if fs["section"] else "")] if x]
        return dict(first_page=a, last_page=b, votes=votes, ev=(["front:" + ",".join(fl)] if a in front else []) + ev,
                    split=split, date=None, conf=None)

    res = []
    for a, b in segs:
        L = b - a + 1
        o = mk(a, b)
        if L > 1.6 * max(per, nominal, 1):
            parts = max(1, round(L / max(per, nominal, 1)))
            for j in range(parts):
                x = a + round(j * L / parts); y = a + round((j + 1) * L / parts) - 1
                res.append(mk(x, y, split=True))
        else:
            res.append(o)
    for o in res:
        if o["votes"]:
            d0, v = o["votes"].most_common(1)[0]
            o["date"], o["conf"] = d0, ("high" if v >= 2 or (v >= 1 and o["first_page"] in front) else "medium")
    # same date twice: adjacent -> merge; otherwise the weaker one loses it
    i = 0
    while i + 1 < len(res):
        x, y = res[i], res[i + 1]
        if x["date"] and x["date"] == y["date"] and x["first_page"] in front and y["first_page"] in front \
                and year < 1913:        # 1919-21: two sections, each with its own masthead -> merged below
            weak = x if x["votes"][x["date"]] < y["votes"][y["date"]] else y
            weak["ev"].append(f"date {weak['date']} also read for the next/previous issue: dropped")
            weak["date"], weak["conf"] = None, None
            i += 1
        elif x["date"] and x["date"] == y["date"]:
            m = mk(x["first_page"], y["last_page"]); m["date"], m["conf"] = x["date"], max(x["conf"], y["conf"],
                                                                                          key=["medium", "high"].index)
            res[i:i + 2] = [m]
        else:
            i += 1
    seen = {}
    for o in res:
        if o["date"]:
            if o["date"] in seen:
                q = seen[o["date"]]
                weak = o if o["votes"][o["date"]] <= q["votes"][q["date"]] else q
                weak["ev"].append(f"date {weak['date']} also given to another issue: dropped")
                weak["date"], weak["conf"] = None, None
                seen[o["date"]] = q if weak is o else o
            else:
                seen[o["date"]] = o
    used = {o["date"] for o in res if o["date"]}
    idx = [i for i, o in enumerate(res) if o["date"]]
    bounds = [-1] + idx + [len(res)]
    for lo, hi in zip(bounds, bounds[1:]):
        gap = list(range(lo + 1, hi))
        if not gap:
            continue
        dlo = res[lo]["date"] if lo >= 0 else None
        dhi = res[hi]["date"] if hi < len(res) else None
        free = [d for d in exp if d not in used and (dlo is None or d > dlo) and (dhi is None or d < dhi)]
        if dlo and dhi and dhi < dlo:
            free = []
        if len(free) == len(gap) and (dlo or dhi or all(res[i]["first_page"] in front for i in gap)):
            for i, d in zip(gap, free):
                res[i]["date"], res[i]["conf"] = d, "medium"
                res[i]["ev"].append("between dated issues, count matches" if (dlo or dhi) else
                                    "every issue starts at a front page and the count matches the month's dates")
        else:
            pick = (free[:len(gap)] if (dlo is not None or dhi is None) else free[-len(gap):])
            if len(pick) < len(gap) and (dlo or dhi):      # out-of-order pages: weekly steps from the nearer anchor
                pick = []
                for j in range(len(gap)):
                    t = dlo + dt.timedelta(days=7 * (j + 1)) if dlo else dhi - dt.timedelta(days=7 * (len(gap) - j))
                    pick.append(t if t in expset and t not in used and t not in pick else None)
            for j, i in enumerate(gap):
                d = pick[j] if j < len(pick) else None
                res[i]["date"], res[i]["conf"] = d, ("low" if d else "none")
                res[i]["ev"].append(f"calendar order ({len(gap)} issues for {len(free)} free dates)")
        used |= {res[i]["date"] for i in gap if res[i]["date"]}
    # undated leftovers (no free publication date) that are short or do not start at a front page: pages of the
    # previous issue (a false front, a second section, a stray page), merged into it
    out = []
    for o in res:
        if o["conf"] == "none" and out and (o["first_page"] not in front
                                            or o["last_page"] - o["first_page"] + 1 < 0.6 * per
                                            or year >= 1913 and o["last_page"] - out[-1]["first_page"] + 1 <= 20):
            q = out[-1]
            q["last_page"] = o["last_page"]
            q["ev"].append(f"p{o['first_page']}-{o['last_page']} undated, merged")
            continue
        out.append(o)
    res = out
    rows = []
    for o in res:
        e = list(o["ev"]) + (["split evenly from a long undated run"] if o["split"] else [])
        rows.append(dict(file=stem, first_page=o["first_page"], last_page=o["last_page"],
                         issue_date=o["date"].isoformat() if o["date"] else "", date_confidence=o["conf"],
                         evidence="; ".join(e)[:400]))
    return rows


def cmd_issues(a):
    P = load_pages(a.work)
    rows = []
    for rec in file_rows():
        stem = Path(rec["hf_path"]).stem
        rows += split_file(rec, P.get(stem, {}))
    # an issue at a month boundary can be in two files (scanned twice) or one of the two is misdated: note both
    where = collections.defaultdict(list)
    for r in rows:
        if r["issue_date"]:
            where[r["issue_date"]].append(r)
    for d, rs in where.items():
        if len(rs) > 1:
            for r in rs:
                oth = [f"{x['file']} p{x['first_page']}-{x['last_page']}" for x in rs if x is not r]
                r["evidence"] = (f"SAME DATE ALSO: {', '.join(oth)}; " + r["evidence"])[:400]
    with open(OUT / "issues_v2.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["file", "first_page", "last_page", "issue_date", "date_confidence", "evidence"])
        w.writeheader(); w.writerows(rows)
    c = collections.Counter(r["date_confidence"] for r in rows)
    print(f"{len(rows)} issues; confidence {dict(c)}")
    by = collections.defaultdict(collections.Counter)
    for r in rows:
        by[r["file"][:4]][r["date_confidence"]] += 1
    for y in sorted(by):
        print(y, dict(by[y]))
    dup = collections.Counter(r["issue_date"] for r in rows if r["issue_date"])
    print("duplicate dates:", [d for d, k in dup.items() if k > 1][:20])


# ---------------------------------------------------------------------------------------------------- locate
STRONG = re.compile(r"\b[O0Qo]r[dlae]\s*[-.,]?\s*Mark[eéc][tf]|Mark[eéc][tf]s?\s*[-—~.,:]*\s*T[o0]p\b", re.I)
HEADER = re.compile(STRONG.pattern + r"|\b(local|home)\s+mark[ec]ts?\b|\bmark[ec]ts?\s+corrected\b|"
                    r"\bproduce\s+mark[ec]t\b|\bmark[ec]t\s+report\b|\bmark[ec]ts?\s+in\s+[O0]rd\b", re.I)
COMS = (r"wheat|whea|corn|c[o0]rn|popcorn|pop\s*corn|oats|[o0]ats|rye|barley|hogs|h[o0]gs|cattle|steers|cows|butter|"
        r"eggs|potatoes|potat[o0]es|hay|chickens|hens|springs|springers|roosters|flour|cream|butterfat|butter\s*fat|"
        r"cockerels|turkeys|ducks|geese|beans|onions|apples|lard|hides|shorts|bran")
COM_RE = re.compile(r"^\W{0,3}(" + COMS + r")\b", re.I)
NUM_RE = re.compile(r"\d")
DIST = re.compile(r"\bsept\b|\bdec\.|cash\s+quotations|closing\s+prices|chicago|kansas\s+city|[o0]maha|st\.?\s+l[o0]uis|new\s+y[o0]rk|minneap|duluth|liverp[o0]ol|"
                  r"receipts|s[o0]uth\s+[o0]maha|sioux\s+city|denver|live\s*stock\s+market|board\s+of\s+trade", re.I)


def com_line(l):
    return bool(COM_RE.search(l[6]) and NUM_RE.search(l[6]))


def page_candidates(d):
    W, H, L = d["W"], d["H"], d["lines"]
    L = sorted(L, key=lambda l: (l[1], l[0]))
    cands = []

    def column_after(x0, x1, y, maxh=0.25):
        """commodity lines below y in the column x0..x1 (a price on the line not required: the OCR often loses the
        dotted leaders and figures); stop at a gap of 4% of the page or 3 non-commodity lines in a row"""
        w = x1 - x0
        col = [l for l in L if y - 5 <= l[1] < y + maxh * H
               and min(l[2], x1) - max(l[0], x0) > 0.5 * min(w, l[2] - l[0]) and (l[2] - l[0]) < 1.6 * w]
        out, lasty, miss = [], y, 0
        for l in col:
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
        if hx1 - hx0 > 0.2 * W:      # a line OCR merged across columns: place the header by its character position
            n = max(1, len(l[6]))
            hx0, hx1 = l[0] + (hx1 - hx0) * m.start() / n, l[0] + (hx1 - hx0) * m.end() / n
        cw = max(hx1 - hx0, 0.12 * W)
        cx = (hx0 + hx1) / 2
        x0, x1 = max(0, cx - cw * 0.75), min(W, cx + cw * 0.75)
        near = [x for x in L if abs(x[1] - l[1]) < 0.012 * H
                and min(x[2], x1) - max(x[0], x0) > 0.5 * (x[2] - x[0])]
        if DIST.search(" ".join(x[6] for x in near)) or re.search(r"quote\s+you", l[6], re.I):
            continue
        rows = column_after(x0, x1, l[3])
        if DIST.search(" ".join(r[6] for r in rows)):
            continue
        coms = {COM_RE.search(r[6]).group(1).lower() for r in rows}
        # a heading is a short line of its own (or a piece of a line merged across columns); "the Ord market" in a
        # sentence is not
        strong = bool(STRONG.search(l[6])) and (len(l[6].strip()) <= 34 or l[2] - l[0] > 0.2 * W)
        if rows:
            box = [min([hx0] + [r[0] for r in rows]), l[1], max([hx1] + [r[2] for r in rows]), max(r[3] for r in rows)]
        else:                        # header read, rows not: a nominal column below it
            box = [x0, l[1], x1, min(H, l[3] + 0.08 * H)]
        score = (6 if strong else 2) + len(coms)
        cands.append(dict(bbox=[int(v) for v in box], header_text=l[6][:80].strip(), score=score, ncom=len(coms),
                          strong=strong))
    # header-less clusters of commodity-price lines in one column
    used = set()
    for i, l in enumerate(L):
        if i in used or not com_line(l):
            continue
        rows = [l]; lasty = l[3]
        for j in range(i + 1, len(L)):
            m2 = L[j]
            if m2[1] - lasty > 0.03 * H:
                break
            if min(m2[2], l[2]) - max(m2[0], l[0]) > 0.3 * (l[2] - l[0]) and com_line(m2):
                rows.append(m2); used.add(j); lasty = m2[3]
        coms = {COM_RE.search(r[6]).group(1).lower() for r in rows}
        if len(coms) < 4:
            continue
        y0 = rows[0][1]
        ctx = " ".join(x[6] for x in L if y0 - 0.03 * H < x[1] < rows[-1][3] + 0.01 * H
                       and min(x[2], rows[0][2]) - max(x[0], rows[0][0]) > 0)
        if DIST.search(ctx):
            continue
        box = [min(r[0] for r in rows), y0, max(r[2] for r in rows), max(r[3] for r in rows)]
        cands.append(dict(bbox=box, header_text="", score=len(coms), ncom=len(coms), strong=False))
    return cands


def cmd_locate(a):
    P = load_pages(a.work)
    iss = list(csv.DictReader(open(OUT / "issues_v2.csv")))
    out, allc = [], []
    for o in iss:
        pages = P.get(o["file"], {})
        best = None
        for p in range(int(o["first_page"]), int(o["last_page"]) + 1):
            if p not in pages:
                continue
            d = pages[p]
            for c in page_candidates(d):
                c = dict(c, page=p, W=d["W"], H=d["H"])
                if best is None or c["score"] > best["score"]:
                    best = c
        merged = best and len(best["header_text"]) > 34      # a header read inside a line merged across columns
        if best and ((best["strong"] and (best["ncom"] >= 1 or not merged)) or (best["header_text"] and best["ncom"] >= 3)
                     or best["ncom"] >= 5 and int(o["file"][:4]) >= 1907):
            # header-less clusters before 1907 were crop statistics and tariff tables in the spot checks
            W, H = best["W"], best["H"]
            b = best["bbox"]
            out.append(dict(issue_date=o["issue_date"], file=o["file"], page=best["page"],
                            bbox=" ".join(f"{v:.4f}" for v in (b[0] / W, b[1] / H, b[2] / W, b[3] / H)),
                            header_text=best["header_text"], score=best["score"], n_commodities=best["ncom"],
                            date_confidence=o["date_confidence"]))
    with open(OUT / "market_locs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["issue_date", "file", "page", "bbox", "header_text", "score", "n_commodities",
                                "date_confidence"])
        w.writeheader(); w.writerows(out)
    by = collections.Counter(o["issue_date"][:4] or o["file"][:4] for o in iss)
    got = collections.Counter(r["issue_date"][:4] or r["file"][:4] for r in out)
    print(f"{len(out)} of {len(iss)} issues with a located column")
    for y in sorted(by):
        print(y, got[y], "/", by[y])


# ---------------------------------------------------------------------------------------------------- crops
MARGIN = (0.035, 0.025, 0.035, 0.06)     # left, top, right, bottom (page fractions): generous, the column may run on


def crop_box(bbox, header=True):
    """the column's box plus generous margins; a column found without its heading gets more room above it"""
    x0, y0, x1, y1 = map(float, bbox.split())
    top = MARGIN[1] if header else MARGIN[1] + 0.035
    return (max(0.0, x0 - MARGIN[0]), max(0.0, y0 - top), min(1.0, x1 + MARGIN[2]), min(1.0, y1 + MARGIN[3]))


def render_crop(pdf, page, box, out_png, dpi=300):
    info = subprocess.run(["pdfinfo", "-f", str(page), "-l", str(page), str(pdf)], capture_output=True, text=True).stdout
    m = re.search(rf"Page\s+{page} size:\s+([\d.]+) x ([\d.]+)", info) or re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    PWpt, PHpt = float(m.group(1)), float(m.group(2))
    PW, PH = PWpt / 72 * dpi, PHpt / 72 * dpi
    x, y = int(box[0] * PW), int(box[1] * PH)
    w, h = int((box[2] - box[0]) * PW), int((box[3] - box[1]) * PH)
    base = str(out_png)[:-4]
    subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-x", str(x), "-y", str(y),
                    "-W", str(w), "-H", str(h), "-png", "-gray", "-singlefile", str(pdf), base], check=True)
    return w, h


def cmd_crops(a):
    """render every located column (300 dpi, grey PNG) into WORK/crops/ord_quiz/market_crops/ (local scratch), then
    upload the folder to the PRIVATE dataset in one commit (HF allows 128 commits/hour per repo). Crops whose file is
    no longer in the manifest are deleted from HF in the same commit."""
    import hashlib
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi()
    work = Path(a.work); cd = work / "crops"; sub = cd / "ord_quiz/market_crops"; sub.mkdir(parents=True, exist_ok=True)
    locs = list(csv.DictReader(open(OUT / "market_locs.csv")))
    hf = {Path(r["hf_path"]).stem: r["hf_path"] for r in file_rows()}
    names = collections.Counter(f"{r['issue_date']}_p{int(r['page'])}" for r in locs if r["issue_date"])
    byf = collections.defaultdict(list)
    for r in locs:
        byf[r["file"]].append(r)
    rows = []
    for stem in sorted(byf):
        todo = []
        for r in byf[stem]:
            key = f"{r['issue_date']}_p{int(r['page'])}"
            name = (key if r["issue_date"] and names[key] == 1 else
                    f"{r['issue_date'] or 'undated'}_{stem}_p{int(r['page'])}") + ".png"
            todo.append((r, f"ord_quiz/market_crops/{name}", crop_box(r["bbox"], bool(r["header_text"]))))
        pdf = None
        for r, path, box in todo:
            png = cd / path
            if not png.exists():
                if pdf is None:
                    pdf = Path(hf_hub_download(REPO, hf[stem], repo_type="dataset", local_dir=str(work / "dl")))
                render_crop(pdf, int(r["page"]), box, png)
            from PIL import Image
            w, h = Image.open(png).size
            b = png.read_bytes()
            rows.append(dict(issue_date=r["issue_date"], file=stem, page=r["page"], loc_bbox=r["bbox"],
                             crop_bbox=" ".join(f"{v:.4f}" for v in box), width_px=w, height_px=h, dpi=300,
                             bytes=len(b), sha256=hashlib.sha256(b).hexdigest(), crop_path=path,
                             header_text=r["header_text"], date_confidence=r.get("date_confidence", "")))
        if pdf is not None:
            pdf.unlink()
            print(f"{stem}: {len(todo)} crops", flush=True)
    keep = {r["crop_path"] for r in rows}
    for f in sub.iterdir():
        if f"ord_quiz/market_crops/{f.name}" not in keep:
            f.unlink()
    rows.sort(key=lambda r: (r["issue_date"] or "9999", r["file"], int(r["page"])))
    with open(OUT / "market_crops.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["issue_date", "file", "page", "loc_bbox", "crop_bbox", "width_px", "height_px", "dpi",
                                "bytes", "sha256", "crop_path", "header_text", "date_confidence"])
        w.writeheader(); w.writerows(rows)
    shutil.rmtree(work / "dl", ignore_errors=True)
    if not a.no_upload:
        remote = {f for f in api.list_repo_files(REPO, repo_type="dataset") if f.startswith("ord_quiz/market_crops/")}
        stale = sorted(remote - keep)
        for k in range(8):
            try:
                api.upload_folder(folder_path=str(cd), repo_id=REPO, repo_type="dataset",
                                  allow_patterns=["ord_quiz/market_crops/*.png"], delete_patterns=None,
                                  commit_message=f"ord_quiz market crops ({len(rows)})")
                if stale:
                    from huggingface_hub import CommitOperationDelete
                    api.create_commit(REPO, repo_type="dataset", operations=[CommitOperationDelete(p) for p in stale],
                                      commit_message="ord_quiz market crops: remove stale")
                break
            except Exception as e:
                print(f"upload retry {k}: {str(e)[:200]}", flush=True); time.sleep(min(600, 30 * 2 ** k))
    print(f"{len(rows)} crops in the manifest; {sum(r['bytes'] for r in rows) / 1e6:.1f} MB")


def cmd_view(a):
    """render crops locally only (spot checks): --file STEM --page N --bbox 'x0 y0 x1 y1' or --issue DATE"""
    from huggingface_hub import hf_hub_download
    work = Path(a.work); vd = work / "view"; vd.mkdir(parents=True, exist_ok=True)
    hf = {Path(r["hf_path"]).stem: r["hf_path"] for r in file_rows()}
    locs = [r for r in csv.DictReader(open(OUT / "market_locs.csv")) if r["issue_date"] in a.issue] if a.issue else []
    if a.file:
        locs.append(dict(file=a.file, page=a.page, bbox=a.bbox or "0 0 1 1", issue_date=a.file))
    for r in locs:
        pdf = Path(hf_hub_download(REPO, hf[r["file"]], repo_type="dataset", local_dir=str(work / "dl")))
        box = crop_box(r["bbox"]) if a.bbox is None or r.get("issue_date") != a.file else tuple(map(float, r["bbox"].split()))
        png = vd / f"{r['issue_date']}_p{r['page']}.png"
        render_crop(pdf, int(r["page"]), box, png, dpi=a.dpi)
        print(png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["cache", "issues", "locate", "crops", "view"])
    ap.add_argument("--work", required=True)
    ap.add_argument("--issue", nargs="*")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--file"); ap.add_argument("--page"); ap.add_argument("--bbox"); ap.add_argument("--dpi", type=int, default=150)
    a = ap.parse_args()
    dict(cache=cmd_cache, issues=cmd_issues, locate=cmd_locate, crops=cmd_crops, view=cmd_view)[a.cmd](a)


if __name__ == "__main__":
    main()
