#!/usr/bin/env python3
"""Turn pipe-format transcriptions of Dun Reference Book crops into rows.csv, decode ratings, run self-checks.
Usage: python3 scripts/dun/build_rows.py <task_dir> --edition 1910-01 --loc-id jan1910v167p1
<task_dir> holds one .txt per crop, named exactly like the crop image but .txt (e.g. jan1910v167p1_0300_L_c1_s1.txt).
Line formats (fields separated by |):
  T|TOWN|County|map grid|population|banking note|other note       town heading
  F|margin symbol|firm name|line of trade|capital code|credit code|notes   firm line ("(d)" in notes = divided liability)
  X|free-text problem note                                         anything unreadable / odd
Writes <task_dir>/rows.csv and <task_dir>/check_report.txt; exit code 1 if hard errors."""
import argparse, csv, re, sys, difflib
from pathlib import Path
R = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("task_dir"); ap.add_argument("--edition", required=True); ap.add_argument("--loc-id", required=True)
ap.add_argument("--state", default="")
ap.add_argument("--towns-from-index", action="store_true", help="town checks become warnings: assign_towns.py sets the towns")
a = ap.parse_args()
D = Path(a.task_dir)
ALLK = list(csv.DictReader(open(R / "data/dun/keys_ratings.csv")))
_e = a.edition[:7]
_ks = [r for r in ALLK if r["editions_from"] <= _e <= r["editions_to"]] or [r for r in ALLK if r["key_id"] == "k1910"]
KEY_ID = _ks[0]["key_id"]
key = {r["capital_code"]: r for r in _ks}
GR = ["high", "good", "fair", "limited"]
def decode(cap, cred):
    if cap:
        k = key.get(cap)
        if not k: return "", "", "", "unknown_capital_code"
        g = [x for x in GR if cred and k["credit_" + x] == cred]
        return k["worth_low_usd"], k["worth_high_usd"], (g[0] if g else ""), ("" if (not cred or g) else "credit_not_allowed_for_capital")
    if cred:
        k = key["(credit only)"]; g = [x for x in GR if k["credit_" + x] == cred]
        if not g and cred in ("1", "1½", "2", "3", "4"): g = [{"1": "high", "1½": "high", "2": "good", "3": "fair", "4": "limited"}[cred]]
        return "", "", (g[0] if g else ""), ("" if g else "credit_only_not_valid")
    return "", "", "", ""
pat = re.compile(r"_(\d{4})_([LR])_c(\d)_s(\d)\.txt$")
files = sorted([f for f in D.glob("*.txt") if pat.search(f.name)], key=lambda f: (int(pat.search(f.name).group(1)), pat.search(f.name).group(2), int(pat.search(f.name).group(3)), int(pat.search(f.name).group(4))))
def _qcount(fp):
    ts = [l for l in open(fp, encoding="utf-8") if l.startswith("T|")]
    q = [l for l in ts if l.split("|")[1].strip() in ("?", "") and l.rstrip("\n").split("|")[-1].strip().lower() == "cont"]
    return bool(ts) and ts[0] in q, len(q)
BAND_PAGES = set()
for f in files:
    img, side, col, seg = pat.search(f.name).groups()
    if seg == "1":
        first_q, nq = _qcount(f)
        if first_q and nq >= 2: BAND_PAGES.add((img, side))
page_top_town = ""; band_page = False
# town consistency under full-width city headings: below such a heading all five columns belong to that city, so if
# 3+ columns of one printed page start the same vertical segment by continuing the same town, a column starting that
# segment with a different continued town is flagged (the Davenport-under-CUMMING error of the 2026-12-06 test).
_cont_start = {}
for f in files:
    img_, side_, col_, seg_ = pat.search(f.name).groups()
    for l_ in open(f, encoding="utf-8"):
        if l_.startswith("T|"):
            q_ = (l_.rstrip("\n").split("|") + [""] * 7)
            if q_[6].strip().lower() == "cont":
                _cont_start[(img_, side_, seg_, col_)] = (q_[1].strip().upper() or "?", f.name)
            break
_town_errors = []
for (img_, side_, seg_) in {k[:3] for k in _cont_start}:
    starts = {k[3]: v for k, v in _cont_start.items() if k[:3] == (img_, side_, seg_)}
    cnt = {}
    for t_, _ in starts.values():
        if t_ != "?": cnt[t_] = cnt.get(t_, 0) + 1
    if seg_ != "1" and cnt:
        # below the top segment, an unknown continued town next to a column that names its continued town is suspect:
        # build_rows would silently carry the previous town forward (how Davenport rows ended up under CUMMING)
        for c_, (t_, fn_) in sorted(starts.items()):
            if t_ == "?":
                _town_errors.append(f"{fn_}:1: town check: this crop continues an unknown town ('?') but another column at segment {seg_} "
                                    f"continues {max(cnt, key=cnt.get)}; look for a full-width city heading above and name the town")
    band = [t_ for t_, n_ in cnt.items() if n_ >= 3]
    if band:
        for c_, (t_, fn_) in sorted(starts.items()):
            if t_ not in (band[0], "?"):
                _town_errors.append(f"{fn_}:1: town check: {sum(cnt.values())} columns of this page continue {band[0]} at segment {seg_}, "
                                    f"but this crop continues {t_}; check for a full-width city heading above it")
rows, problems, errors = [], [], _town_errors; towninfo = {}; band_town = None; prev_col_last = None; has_band = False; qn = 0
town = county = pop = bank = ""; state = a.state; last_key_in_col = None; prev_col = None
for f in files:
    img, side, col, seg = pat.search(f.name).groups(); colid = (img, side, col)
    if colid != prev_col:
        if prev_col is not None: prev_col_last = town
        if prev_col is None or prev_col[:2] != colid[:2]:   # new printed page
            page_top_town = town; band_page = colid[:2] in BAND_PAGES
        line = 0; last_key_in_col = None; prev_col = colid; qn = 0
        s1 = [l for l in open(f, encoding="utf-8") if l.startswith("T|")]
        qs = [l for l in s1 if l.split("|")[1].strip() in ("?", "") and l.rstrip("\n").split("|")[-1].strip().lower() == "cont"]
        has_band = bool(s1) and s1[0] in qs and len(qs) >= 2
    first_f = True; saw_t = False
    for n, raw in enumerate(open(f, encoding="utf-8"), 1):
        raw = raw.rstrip("\n")
        if not raw.strip() or raw.startswith("#"): continue
        p = raw.split("|")
        if p[0] == "X": problems.append(f"{f.name}:{n}: {raw[2:]}"); continue
        if p[0] == "S":                                                    # state change: S|ILLINOIS
            # a bare "S" (no state name) keeps the current state; it used to crash the whole task (1920 D.C., 2026-12-11)
            if len(p) > 1 and p[1].strip(): state = p[1].strip()
            else: errors.append(f"{f.name}:{n}: state line with no state name (S|STATE); the state above is kept")
            continue
        if p[0] == "T":
            p += [""] * 7
            if p[6].strip().lower() == "cont":          # continuation: town heading is above this crop
                if p[1].strip() in ("?", ""):
                    # unknown town. Pages that continue a city from the previous page start with a band across all
                    # five columns, separated by a rule; below it each column resumes the previous column's town.
                    qn += 1
                    if band_page and qn == 1:
                        town = page_top_town; county, pop, bank = towninfo.get((state, town), ("", "", ""))
                    elif band_page and qn == 2:
                        town = prev_col_last or town; county, pop, bank = towninfo.get((state, town), ("", "", ""))
                    saw_t = True; continue
                town = p[1].strip(); county, pop, bank = towninfo.get((state, town), ("", "", "")); saw_t = True; continue
            if p[1].strip() in ("?", ""):
                # a new town heading with no name would silently mislabel every row below it (2026-12-06 whole-spread test)
                errors.append(f"{f.name}:{n}: town check: new town heading with no town name; read the heading (if a full-width "
                              f"city heading is cut off in this crop, take the name from the neighbouring columns' crops)")
            town, county, pop, bank = p[1].strip(), p[2].strip(), p[4].strip().replace(",", ""), p[5].strip()
            towninfo[(state, town)] = (county, pop, bank); saw_t = True
            if pop and not pop.isdigit(): errors.append(f"{f.name}:{n}: population not numeric: {pop}")
            continue
        if p[0] == "F" and not saw_t: errors.append(f"{f.name}:{n}: crop must start with a T| line (use T|TOWN|||||cont when continued)"); saw_t = True
        if p[0] != "F": errors.append(f"{f.name}:{n}: line does not start with T|, F|, S| or X|"); continue
        p += [""] * 7; sym, firm, trade, cap, cred, note = [x.strip() for x in p[1:7]]
        k = (firm, cap, cred)
        first_f = False; line += 1
        if not firm: errors.append(f"{f.name}:{n}: empty firm name")
        lo, hi, grade, flag = decode(cap, cred)
        # Keys are verified (IA "mercantileagency<year>dunr" leaf n1) for 1910 and 1912-14, 1916-20; the 1911 and 1915 keys are
        # hidden by bookplates and 1921-24 were not seen (1924: limited column only). In unverified years a credit code outside
        # the key is a warning (kept in check_flag and the report), not a hard error that would push workers to "correct" it.
        # (Until 2026-12-06 k1910 was applied to 1912-24 too; it forbids K 3, which the 1912+ keys allow.)
        if flag and flag == "credit_not_allowed_for_capital" and a.edition[:4] in ("1911", "1915", "1921", "1922", "1923", "1924"):
            problems.append(f"{f.name}:{n}: WARNING {flag} (key not verified for {a.edition[:4]}): {firm} | {cap} {cred}")
        elif flag: errors.append(f"{f.name}:{n}: {flag}: {firm} | {cap} {cred}")
        rows.append(dict(edition_date=a.edition, loc_id=a.loc_id, image=int(img), side=side, column=int(col), segment=int(seg), line=line,
                         state=state, town=town or "(continued from previous task)", county=county, town_population_if_given=pop, banking_note=bank,
                         margin_trade_symbol=sym, firm_name=firm, line_of_trade=trade, capital_rating_code=cap, credit_rating_code=cred,
                         divided_liability_d=int("(d)" in note), worth_low_usd=lo, worth_high_usd=hi, credit_grade=grade,
                         notes=note.replace("(d)", "").strip(" ;"), check_flag=flag, key_id=KEY_ID, _seg=(img, side, col, seg)))
    if not first_f and False: pass
# remove overlap between vertically adjacent crops of one column
def kn(r): return r["firm_name"].lower().replace(" ", "").replace(".", "")
def merge_into(x, y):
    """x (upper crop) and y (lower crop) are the same printed line; keep the more complete reading in x."""
    for f in ("line_of_trade", "capital_rating_code", "credit_rating_code", "notes", "margin_trade_symbol"):
        if not x[f] and y[f]: x[f] = y[f]
        elif x[f] and y[f] and x[f] != y[f]:
            if f in ("line_of_trade", "notes") and len(y[f]) > len(x[f]): x[f] = y[f]
            elif f in ("capital_rating_code", "credit_rating_code"): x["check_flag"] = (x["check_flag"] + ";overlap_disagree").strip(";")
    if y["divided_liability_d"]: x["divided_liability_d"] = 1
    lo, hi, grade, flag = decode(x["capital_rating_code"], x["credit_rating_code"])
    x["worth_low_usd"], x["worth_high_usd"], x["credit_grade"] = lo, hi, grade
segs = {}
for r in rows: segs.setdefault(r["_seg"], []).append(r)
order_ = list(segs); dropped = 0
for a_, b_ in zip(order_, order_[1:]):
    if a_[:3] != b_[:3]: continue
    A, B = segs[a_], segs[b_]
    best = 0
    for k in range(1, min(len(A), len(B), 15) + 1):   # longest suffix of A equal (by firm name) to a prefix of B
        if all(difflib.SequenceMatcher(None, kn(x), kn(y)).ratio() >= 0.85 for x, y in zip(A[-k:], B[:k])): best = k
    for x, y in zip(A[len(A) - best:], B[:best]): merge_into(x, y)
    segs[b_] = B[best:]; dropped += best
rows = [r for s_ in order_ for r in segs[s_]]
line_by_col = {}
for r in rows:
    c = r["_seg"][:3]; line_by_col[c] = line_by_col.get(c, 0) + 1; r["line"] = line_by_col[c]
for r in rows: del r["_seg"]
if a.towns_from_index:
    problems += ["(town set by the town index) " + e for e in errors if "town check:" in e]
    errors = [e for e in errors if "town check:" not in e]
seg_counts = {}
for r in rows: seg_counts[(r["image"], r["side"], r["column"], r["segment"])] = seg_counts.get((r["image"], r["side"], r["column"], r["segment"]), 0) + 1
thin = [f"{k}: {v} rows" for k, v in seg_counts.items() if v < 20]
missing = [f.name.replace(".txt", ".jpg") for f in []]
with open(D / "rows.csv", "w", newline="") as fh:
    if rows:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
rep = [f"files: {len(files)}  rows: {len(rows)}  (overlap duplicates removed: {dropped})  towns: {len(set((r['state'], r['town']) for r in rows))}",
       f"rated (capital code): {sum(1 for r in rows if r['capital_rating_code'])}  credit-only: {sum(1 for r in rows if r['credit_rating_code'] and not r['capital_rating_code'])}  unrated: {sum(1 for r in rows if not r['capital_rating_code'] and not r['credit_rating_code'])}",
       f"HARD ERRORS ({len(errors)}):"] + errors + [f"segments with <20 rows (check they are really short, e.g. page end) ({len(thin)}):"] + thin + [f"X problem notes ({len(problems)}):"] + problems
open(D / "check_report.txt", "w").write("\n".join(rep) + "\n"); print("\n".join(rep[:3 + min(len(errors), 30)]))
sys.exit(1 if errors else 0)
