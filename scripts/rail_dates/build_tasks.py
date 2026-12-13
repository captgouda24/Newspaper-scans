"""Build the rail_town and rail_segment queue tasks (notes/rail_dates.md, work/types/rail_town.md, rail_segment.md).

rail_town (one task per rail-window town, data/rail_dates/window_towns.csv; both-sided towns first): the town's
name (and its GNIS variants) is searched in the Internet Archive OCR of Poor's Manual (26 editions 1869-1903, Poor's
1860 History) and of the Railroad Gazette's December-February issues (annual construction records and the weekly
construction news), near an opening verb and a year around the town's Atack bracket. The best pages (at most
MAX_CROPS) are cropped to the matching paragraph with the page's hOCR word boxes, and each crop is saved with its
OCR text. rail_segment (one task per page of the Gazette's annual "Record of New Railroad Construction" 1871-1916
and of Poor's construction tables): the page is cut into column pieces readable at the model's image size.

Images are public domain (pre-1929 US publications) and are staged on the public HF dataset
captgouda24/newspaper-ads-data under rail_sources/rail_town/<town_key>/ and rail_sources/rail_segment/<page id>/.

    python3 scripts/rail_dates/build_tasks.py towns IA_DIR OUT [--only both|rest|all] [--limit N] [--keys a,b]
    python3 scripts/rail_dates/build_tasks.py segments IA_DIR OUT [--limit N]
    python3 scripts/rail_dates/build_tasks.py stage OUT [--kind rail_town|rail_segment]     # upload images to HF
    python3 scripts/rail_dates/build_tasks.py queue OUT QUEUE_WORKTREE [--kind ...]        # write task rows + params

IA_DIR holds the OCR fetched by rail_sources.py fetch-poors / fetch-gazette (both into IA_DIR/poors, IA_DIR/gazette).
OUT gets params/<task id>.json and img/<kind>/<key>/NN.jpg.
"""
import argparse
import csv
import gzip
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rail_sources as rs  # noqa: E402
from poors_search import VOLS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HF_REPO = "captgouda24/newspaper-ads-data"
HF_PREFIX = "rail_sources"
MAX_CROPS = 8
MAX_PAGES = 8          # pages whose hOCR is fetched per town (the best by search-text score)
MIN_SCORE = 5
# The Gazette's IA hOCR (sim_railway-age scans) has unusable word boxes (overlapping columns, doubled words: crops
# land on the wrong text), so town crops come from Poor's only; the Gazette's construction records reach the towns
# through the rail_segment pages (whole pages cut by column) and match_segments.py.
GAZETTE_IN_TOWNS = False

STATE_ABBR = {
    "Alabama": ["Ala"], "Arizona": ["Ariz", "A. T", "Arizona Territory"], "Arkansas": ["Ark"],
    "California": ["Cal", "Calif"], "Colorado": ["Col", "Colo"], "Connecticut": ["Conn"], "Delaware": ["Del"],
    "District of Columbia": ["D. C"], "Florida": ["Fla"], "Georgia": ["Ga"], "Idaho": ["Ida", "I. T"],
    "Illinois": ["Ill"], "Indiana": ["Ind"], "Iowa": ["Ia", "la"],  # "la." is the usual OCR of "Ia." "Kansas": ["Kan", "Kans"], "Kentucky": ["Ky"],
    "Louisiana": ["La"], "Maine": ["Me"], "Maryland": ["Md"], "Massachusetts": ["Mass"], "Michigan": ["Mich"],
    "Minnesota": ["Minn"], "Mississippi": ["Miss"], "Missouri": ["Mo"], "Montana": ["Mont", "M. T"],
    "Nebraska": ["Neb", "Nebr"], "Nevada": ["Nev"], "New Hampshire": ["N. H"], "New Jersey": ["N. J"],
    "New Mexico": ["N. M", "N. Mex"], "New York": ["N. Y"], "North Carolina": ["N. C"],
    "North Dakota": ["Dak", "N. D", "N. Dak", "Dakota"], "Ohio": ["O"], "Oklahoma": ["Okla", "Ind. T", "I. T"],
    "Oregon": ["Ore", "Or"], "Pennsylvania": ["Pa", "Penn"], "Rhode Island": ["R. I"], "South Carolina": ["S. C"],
    "South Dakota": ["Dak", "S. D", "S. Dak", "Dakota"], "Tennessee": ["Tenn"], "Texas": ["Tex"], "Utah": ["U. T"],
    "Vermont": ["Vt"], "Virginia": ["Va"], "Washington": ["Wash", "W. T"], "West Virginia": ["W. Va"],
    "Wisconsin": ["Wis"], "Wyoming": ["Wyo", "W. T"],
}
POSTAL = {"Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
          "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
          "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY",
          "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI",
          "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
          "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
          "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
          "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
          "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
          "Wisconsin": "WI", "Wyoming": "WY"}
OPEN = re.compile(r"\b(opened|completed|finished|track\s+(was\s+)?laid|reached|extended\s+to|put\s+in\s+operation"
                  r"|began\s+running|first\s+train)", re.I)
BUILD = re.compile(r"\b(built|constructed|construction|extension|graded|located|track)\b", re.I)
YEAR = re.compile(r"\b1[89]\d\d\b")
OFFICER = re.compile(r"(President|Secretary|Treasurer|Superintendent|Director|Auditor|Agent|Engineer|Counsel|"
                     r"Manager|Master|Clerk|OFFICE|Office|ADDRESS)", re.I)
COMPANY = re.compile(r"^(\s*,\s*[A-Z][\w.' -]{2,25}?)?\s*(and|&)\s+[A-Z][\w.' -]{2,30}?\s*(R\.\s*R|Railroad|Railway|RR|Ry|"
                     r"Rail\s*road)\b")


def norm_key(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def name_variants(town, gnis_id, variants):
    """the town's name, its St./Saint, Ft./Fort, Mt./Mount forms, and GNIS variant names (4+ letters). A LoC place
    list ("Columbia;Union;Orangeburg") is the paper's towns: the first is this town."""
    town = town.split(";")[0].strip()
    out = [town]
    swaps = [(r"^Saint\b", "St."), (r"^St\.?\s", "Saint "), (r"^Fort\b", "Ft."), (r"^Ft\.?\s", "Fort "),
             (r"^Mount\b", "Mt."), (r"^Mt\.?\s", "Mount ")]
    for a, b in swaps:
        if re.search(a, town):
            out.append(re.sub(a, b, town).replace(". ", ". ").strip())
    for v in variants.get(str(gnis_id), [])[:4]:
        if len(norm_key(v)) >= 4 and norm_key(v) not in {norm_key(x) for x in out}:
            out.append(v)
    return out


def load_variants():
    out = {}
    with gzip.open(ROOT / "data/national/gazetteer_gnis_variants.csv.gz", "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.setdefault(r["gnis_id"], []).append(r["variant"])
    return out


def state_re(state):
    alts = [re.escape(state)] + [re.escape(a).replace(r"\ ", r"\s*") + r"\.?" for a in STATE_ABBR.get(state, [])]
    return re.compile(r"(?<![A-Za-z])(" + "|".join(alts) + r")(?![a-z])")


OTHER_STATES = {s: state_re(s) for s in STATE_ABBR}


_AMBIG = {}


def ambiguous(name):
    """True if populated places of this name exist in two or more states (GNIS): a hit then needs the state nearby"""
    if not _AMBIG:
        with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                _AMBIG.setdefault(norm_key(r["name"]), set()).add(r["state"])
    return len(_AMBIG.get(norm_key(name), ())) >= 2


def score_context(ctx, name_end, state, lo, hi, need_state=False):
    """score of a hit from its context text (name at ctx[:name_end] end): verb, year in the window, state.
    need_state: the name is shared by places in other states, so without the state nearby the hit scores 0."""
    sc = 0
    if need_state and not state_re(state).search(ctx):
        return 0
    years = [int(y) for y in YEAR.findall(ctx)]
    if any(lo - 5 <= y <= hi + 5 for y in years):
        sc += 3
    elif years:
        sc += 1
    if OPEN.search(ctx):
        sc += 3
    elif BUILD.search(ctx):
        sc += 1
    if state_re(state).search(ctx):
        sc += 2
    before = ctx[max(0, name_end - 90):name_end]
    if OFFICER.search(before) and not OPEN.search(ctx[name_end:name_end + 80]):
        sc -= 4            # an officer's address ("President ... Toledo, Iowa"), not a line
    if COMPANY.match(ctx[name_end:name_end + 60]) and need_state and not state_re(state).search(ctx[name_end:name_end + 120]):
        sc -= 3            # the name inside another company's name ("Toledo, Peoria and Western RR")
    after = ctx[name_end:name_end + 14]
    m = re.match(r"\s*,\s*([A-Z][A-Za-z. ]{1,10})", after)
    if m:
        own = state_re(state).match(m.group(1))
        other = any(r.match(m.group(1)) for s, r in OTHER_STATES.items() if s != state
                    and not set(STATE_ABBR.get(s, [])) & set(STATE_ABBR.get(state, [])))
        if own:
            sc += 2
        elif other:
            sc -= 4
    return sc


def editions_for(lo, hi):
    """Poor's editions to search: edition years lo-3 .. hi+10 (brackets can be wrong by years: Woodsfield OH); the 1860 History for brackets that start by 1860;
    for a bracket ending before the first edition, the first three editions (their histories)."""
    yrs = sorted(set(VOLS.values()))
    out = [i for i, y in VOLS.items() if y != 1860 and lo - 3 <= y <= hi + 10]
    if lo <= 1860:
        out += [i for i, y in VOLS.items() if y == 1860]
    if hi < 1870:
        out += [i for i, y in VOLS.items() if y in yrs[1:4]]
    return list(dict.fromkeys(out))


def search_town(d_poors, d_gaz, gaz_issues, rec_pages, t, names):
    """candidate pages [(score, source, ident, leaf, edition label)] from the local search text, best first"""
    lo, hi, state = int(t["rail_lo"]), int(t["rail_hi"]), t["state"]
    pats = [re.compile(r"(?<![A-Za-z])" + r"\s+".join(re.escape(w) for w in n.split()) + r"(?![a-z])", re.I) for n in names]
    best = {}
    amb = {n: ambiguous(n) for n in names}

    def scan(d, ident, label, src, bonus_pages=frozenset()):
        x = rs.load(d, ident)
        if not x:
            return
        text, st, _ = x
        for n, p in zip(names, pats):
            for m in p.finditer(text):
                if not m.group(0)[0].isupper():
                    continue
                a = max(0, m.start() - 300)
                ctx = text[a:m.end() + 300]
                sc = score_context(ctx, m.end() - a, state, lo, hi, need_state=amb[n] or src == "gazette")
                lf = rs.leaf_of(st, m.start())
                if (ident, lf) in bonus_pages:
                    sc += 4
                k = (ident, lf)
                if sc >= MIN_SCORE and sc > best.get(k, (-99,))[0]:
                    best[k] = (sc, src, ident, lf, label)

    for ident in editions_for(lo, hi):
        y = VOLS[ident]
        scan(d_poors, ident, "Poor's History of the Railroads and Canals (1860)" if y == 1860
             else f"Poor's Manual of the Railroads, {y} edition", "poors")
    if not GAZETTE_IN_TOWNS:
        return sorted(best.values(), key=lambda x: (-x[0], x[3]))
    recs = {(r["ident"], r["leaf"]) for r in rec_pages}
    for date, ident in gaz_issues:
        ry = rs.record_year(date)
        if lo - 2 <= ry <= hi + 8:
            scan(d_gaz, ident, f"Railroad Gazette, {date}", "gazette", recs)
    return sorted(best.values(), key=lambda x: (-x[0], x[3]))


def town_crops(t, names, cands, img_dir, cache):
    """fetch hOCR + page images of the best candidate pages; returns crop records (best first, <= MAX_CROPS)"""
    lo, hi, state = int(t["rail_lo"]), int(t["rail_hi"]), t["state"]
    out, per_ident = [], {}
    for sc0, src, ident, leaf, label in cands[:MAX_PAGES]:
        if len(out) >= MAX_CROPS:
            break
        if per_ident.get(ident, 0) >= 2:
            continue
        d = cache["poors"] if src == "poors" else cache["gazette"]
        x = rs.load(d, ident)
        try:
            hocr = rs.page_hocr(ident, x[2][leaf], cache["hocr"])
        except Exception as e:
            print(f"  hocr {ident} n{leaf}: {e}", file=sys.stderr)
            continue
        size, words, pars = rs.words_of(hocr)
        if not size or not words:
            continue
        hits = []
        for n in names:
            for idx in rs.find_words(words, n):
                box = rs.column_box(size, words, idx) if src == "gazette" else rs.crop_box(size, words, pars, idx)
                txt = rs.text_in(words, box, size)
                i = txt.find(words[idx[0]][4])
                sc = score_context(txt, (i + len(n)) if i >= 0 else 0, state, lo, hi,
                                   need_state=ambiguous(n) or src == "gazette") + (sc0 - MIN_SCORE > 4) * 2
                hits.append((sc, box, txt))
        hits.sort(key=lambda h: -h[0])
        kept = []
        for sc, box, txt in hits:
            if sc < MIN_SCORE - 1 or any(_overlap(box, k[1]) > 0.3 for k in kept):
                continue
            kept.append((sc, box, txt))
            if len(kept) >= 3:
                break
        if not kept:
            continue
        try:
            page = rs.page_image(ident, leaf, cache["pages"], len(x[2]))
        except Exception as e:
            print(f"  image {ident} n{leaf}: {e}", file=sys.stderr)
            continue
        for sc, box, txt in kept:
            if len(out) >= MAX_CROPS:
                break
            k = len(out) + 1
            f = img_dir / f"{k:02d}.jpg"
            try:
                w, h = rs.cut(page, box, str(f))
            except Exception as e:
                print(f"  crop {ident} n{leaf}: {e}", file=sys.stderr)
                continue
            out.append({"image": k, "file": f.name, "source": src, "label": label, "ia_identifier": ident, "leaf": leaf,
                        "box": [round(v, 4) for v in box], "size": [w, h], "score": sc,
                        "page_url": f"https://archive.org/details/{ident}/page/n{leaf}",
                        "ocr_text": txt[:1500]})
        per_ident[ident] = per_ident.get(ident, 0) + 1
    return out


def _overlap(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    ar = (a[2] - a[0]) * (a[3] - a[1])
    return ix * iy / ar if ar else 0


def town_order(rows):
    """both-sided towns first, then by bracket width (narrow first: fewer editions to read), then key"""
    return sorted(rows, key=lambda r: (r["both_sided"] != "1", int(r["rail_hi"]) - int(r["rail_lo"]), r["town_key"]))


def write_json(path, obj):
    """atomic: a reader (the queue step, a second build) never sees half a file"""
    part = f"{path}.part{os.getpid()}"
    with open(part, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
    os.replace(part, path)


def town_tid(key):
    return "RT_" + re.sub(r"[^A-Za-z0-9_]", "", key)


def cmd_towns(a):
    ia, out = Path(a.ia_dir), Path(a.out)
    cache = {"poors": str(ia / "poors"), "gazette": str(ia / "gazette"), "hocr": str(ia / "hocr"),
             "pages": str(ia / "pages")}
    for k in ("hocr", "pages"):
        os.makedirs(cache[k], exist_ok=True)
    rows = town_order(list(csv.DictReader(open(a.towns_csv or ROOT / "data/rail_dates/window_towns.csv", encoding="utf-8"))))
    if a.only == "both":
        rows = [r for r in rows if r["both_sided"] == "1"]
    elif a.only == "rest":
        rows = [r for r in rows if r["both_sided"] != "1"]
    if a.keys:
        ks = set(a.keys.split(","))
        rows = [r for r in rows if r["town_key"] in ks]
    rows = rows[:a.limit] if a.limit else rows
    variants = load_variants()
    gaz = rs.gazette_issues(cache["gazette"])
    rec = rs.record_pages(cache["gazette"], gaz)
    (out / "params").mkdir(parents=True, exist_ok=True)
    for ident in VOLS:          # load the search texts once, before the threads
        rs.load(cache["poors"], ident)
    ambiguous("x")
    import concurrent.futures
    # several towns at once: archive.org takes seconds to answer each request; rail_sources.http still starts at
    # most one request per PACE seconds over all threads
    with concurrent.futures.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda x: one_town(a, out, cache, variants, gaz, rec, len(rows), *x), enumerate(rows, 1)))


def one_town(a, out, cache, variants, gaz, rec, total, n, t):
    if True:
        tid = town_tid(t["town_key"])
        pf = out / "params" / f"{tid}.json"
        if pf.exists() and not a.force:
            return
        names = name_variants(t["town"], t["gnis_id"], variants)
        cands = search_town(cache["poors"], cache["gazette"], gaz, rec, t, names)
        img_dir = out / "img" / "rail_town" / t["town_key"]
        img_dir.mkdir(parents=True, exist_ok=True)
        crops = town_crops(t, names, cands, img_dir, cache)
        P = {"task_id": tid, "type": "rail_town", "schema": "rail_town/v1", "town_key": t["town_key"],
             "town": t["town"].split(";")[0].strip(), "state": t["state"], "state_abbr": POSTAL.get(t["state"], ""), "gnis_id": t["gnis_id"],
             "names_searched": names, "lat": t["lat"], "lon": t["lon"], "rail_lo": int(t["rail_lo"]),
             "rail_hi": int(t["rail_hi"]), "both_sided": t["both_sided"] == "1",
             "hf_repo": HF_REPO, "hf_dir": f"{HF_PREFIX}/rail_town/{t['town_key']}",
             "candidates": len(cands), "crops": crops}
        write_json(pf, P)
        print(f"[{n}/{total}] {tid}: {len(cands)} candidate pages, {len(crops)} crops", flush=True)


def columns(im, min_gap=0.006):
    """x ranges of the text columns of a page image (vertical white gutters in the middle 80% of the page)"""
    import numpy as np
    g = np.asarray(im.convert("L"), dtype=np.uint8)
    H, W = g.shape
    band = g[int(0.1 * H):int(0.9 * H)]
    ink = (band < 128).mean(axis=0)
    white = ink < 0.004
    cols, x, gap = [], 0, int(min_gap * W)
    runs = []
    while x < W:
        if white[x]:
            s = x
            while x < W and white[x]:
                x += 1
            if x - s >= gap and 0.08 * W < (s + x) / 2 < 0.92 * W:
                runs.append(((s + x) // 2))
        x += 1
    edges = [0] + runs + [W]
    for a, b in zip(edges, edges[1:]):
        if b - a > 0.12 * W:
            cols.append((a, b))
    return cols or [(0, W)]


def page_pieces(page, out_dir, max_h=2000, overlap=120):
    """column strips cut into pieces at most max_h high (overlapping), saved as JPEGs; returns piece records"""
    from PIL import Image
    im = Image.open(page)
    W, H = im.size
    out = []
    cols = columns(im)
    if len(cols) > 5:      # a table page: halves instead of many narrow strips
        cols = [(0, W // 2 + 40), (W // 2 - 40, W)]
    for ci, (a, b) in enumerate(cols):
        y = 0
        while y < H:
            y1 = min(H, y + max_h)
            k = len(out) + 1
            c = im.crop((max(0, a - 15), y, min(W, b + 15), y1)).convert("L")
            if max(c.size) > 1800:
                r = 1800 / max(c.size)
                c = c.resize((int(c.size[0] * r), int(c.size[1] * r)))
            f = out_dir / f"{k:02d}.jpg"
            c.save(f, "JPEG", quality=85)
            out.append({"image": k, "file": f.name, "column": ci + 1, "box": [round(max(0, a - 15) / W, 4), round(y / H, 4),
                                                                              round(min(W, b + 15) / W, 4), round(y1 / H, 4)],
                        "size": list(c.size)})
            if y1 >= H:
                break
            y = y1 - overlap
    return out


def cmd_segments(a):
    ia, out = Path(a.ia_dir), Path(a.out)
    pages_dir = ia / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    gaz = rs.gazette_issues(str(ia / "gazette"))
    recs = [dict(r, source="gazette") for r in rs.record_pages(str(ia / "gazette"), gaz)]
    recs += [dict(r, source="poors") for r in rs.poors_table_pages(str(ia / "poors"))]
    recs.sort(key=lambda r: (r["year"], r["ident"], r["leaf"]))
    if a.limit:
        recs = recs[:a.limit]
    (out / "params").mkdir(parents=True, exist_ok=True)
    for n, r in enumerate(recs, 1):
        key = f"{r['ident']}_n{r['leaf']}"
        tid = "RS_" + re.sub(r"[^A-Za-z0-9_]", "_", key)
        pf = out / "params" / f"{tid}.json"
        if pf.exists() and not a.force:
            continue
        try:
            src_dir = str(ia / ("gazette" if r["source"] == "gazette" else "poors"))
            page = rs.page_image(r["ident"], r["leaf"], str(pages_dir), len(rs.load(src_dir, r["ident"])[2]))
        except Exception as e:
            print(f"  image {key}: {e}", file=sys.stderr)
            continue
        d = out / "img" / "rail_segment" / key
        d.mkdir(parents=True, exist_ok=True)
        pieces = page_pieces(page, d)
        label = (f"Railroad Gazette, {r['date']}" if r["source"] == "gazette"
                 else f"Poor's Manual of the Railroads, {VOLS.get(r['ident'], '')} edition")
        P = {"task_id": tid, "type": "rail_segment", "schema": "rail_segment/v1", "page_key": key,
             "source": r["source"], "label": label, "record_year": r["year"], "ia_identifier": r["ident"],
             "leaf": r["leaf"], "page_url": f"https://archive.org/details/{r['ident']}/page/n{r['leaf']}",
             "ocr_rows": r["rows"], "hf_repo": HF_REPO, "hf_dir": f"{HF_PREFIX}/rail_segment/{key}", "crops": pieces}
        write_json(pf, P)
        print(f"[{n}/{len(recs)}] {tid}: {len(pieces)} pieces", flush=True)


def cmd_stage(a):
    """upload img/<kind>/ to HF rail_sources/<kind>/ (one commit per call; only rail_sources/ is written)"""
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ.get("HF_TOKEN", "dummy"))     # (the session proxy supplies the real token)
    for kind in a.kind.split(","):
        src = Path(a.out) / "img" / kind
        api.upload_folder(folder_path=str(src), path_in_repo=f"{HF_PREFIX}/{kind}", repo_id=HF_REPO,
                          repo_type="dataset", allow_patterns=["*.jpg"],
                          commit_message=f"rail_sources/{kind}: crops for the {kind} queue tasks (public domain, IA)")
        print(f"staged {kind}: {sum(1 for _ in src.rglob('*.jpg'))} images")


EST_MIN = {"rail_town": 2, "rail_segment": 4}
PRIORITY = {"rail_town": 1, "rail_segment": 1}     # rail_town: both-sided towns 1, the others 2


def cmd_queue(a):
    """append the built tasks to tasks/tasks.csv and write tasks/params/<id>.json in a queue-state checkout
    (commit and push are left to the caller). Tasks with no crops are not queued."""
    out, wt = Path(a.out), Path(a.worktree)
    have = set()
    tcsv = wt / "tasks" / "tasks.csv"
    with open(tcsv, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            have.add(r["task_id"])
    rows = []
    for pf in sorted((out / "params").glob("*.json")):
        P = json.load(open(pf, encoding="utf-8"))
        if P["type"] not in a.kind.split(",") or P["task_id"] in have or not P.get("crops"):
            continue
        if P["type"] == "rail_town" and a.only != "all" and bool(P.get("both_sided")) != (a.only == "both"):
            continue
        dst = wt / "tasks" / "params" / f"{P['task_id']}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(P, indent=1, ensure_ascii=False), encoding="utf-8")
        rows.append((P.get("_order", 0), {"task_id": P["task_id"], "type": P["type"], "status": "ready",
                                          "priority": str(PRIORITY[P["type"]] + (P["type"] == "rail_town" and not P.get("both_sided"))), "est_minutes": str(EST_MIN[P["type"]]),
                                          "params": json.dumps({"file": f"tasks/params/{P['task_id']}.json"})}))
    with open(tcsv, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["task_id", "type", "status", "priority", "est_minutes", "params"])
        for _, r in rows:
            w.writerow(r)
    print(f"queued {len(rows)} tasks")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("towns"); t.add_argument("ia_dir"); t.add_argument("out")
    t.add_argument("--only", choices=["both", "rest", "all"], default="all"); t.add_argument("--limit", type=int)
    t.add_argument("--keys"); t.add_argument("--force", action="store_true"); t.add_argument("--workers", type=int, default=4)
    t.add_argument("--towns-csv", help="towns to build (default data/rail_dates/window_towns.csv)")
    s = sp.add_parser("segments"); s.add_argument("ia_dir"); s.add_argument("out"); s.add_argument("--limit", type=int)
    s.add_argument("--force", action="store_true")
    g = sp.add_parser("stage"); g.add_argument("out"); g.add_argument("--kind", default="rail_town")
    q = sp.add_parser("queue"); q.add_argument("out"); q.add_argument("worktree"); q.add_argument("--kind", default="rail_town")
    q.add_argument("--only", choices=["both", "rest", "all"], default="all", help="rail_town: both-sided towns, the others, or all")
    a = ap.parse_args()
    {"towns": cmd_towns, "segments": cmd_segments, "stage": cmd_stage, "queue": cmd_queue}[a.cmd](a)


if __name__ == "__main__":
    main()
