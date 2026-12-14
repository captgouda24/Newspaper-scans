#!/usr/bin/env python3
"""Build the canonical market_local dataset: three versioned tables (Parquet + gzipped CSV) from the raw sources.

  coverage   one row per Chronicling America issue in the study's years (YEARS, scripts/markets/years.py: 1870-1922
             until 2026-12-13, no lower bound since; market-city papers' issues only from 1850, the all-CA index's
             first year) (in the market_local scope or left out as a market-city
             paper): held pages, sample layer, decade screen state, read or not (first reading, re-reads, reader model,
             date read), local market report found, number of quotes; plus every issue of the portal (county
             archive) index, source = portal
  prices     one row per transcribed local price quote (each issue's reading in use: its first reading, or the rescue
             re-read that replaced it): paper and place, commodity (normalized), grade text, price as printed and as a
             number, printed and standard units, buy/sell side, market place tier, quality flags (incl. reprinted
             'years ago' reports and reports transcribed twice in an issue), reader model
  papers     one row per paper (lccn) with an issue in YEARS (CA) or in the portal index: title, town, county,
             state, coordinates (with data/ref/ca_title_coord_fixes.csv; portal papers from
             data/portal/reading_titles.csv), language, non-commercial and market-city flags, years held, railroad
             arrival of its town (Atack/DH bracket from data/national/town_rail_arrival.csv.gz)

Authoritative inputs (nothing is read from the old analysis-panel files):
  a queue-state folder (sparse or full checkout, scripts/queue_view.py reads archived results): results/market_local
      (raw readings), done/ markers (date read, reader), tasks/sources/index_markets_local.tsv.gz (scope, sample
      layers) and index_all_ca_1850_1922.tsv.gz (every CA issue, for the market-city papers left out)
  main's parser: scripts/markets/commodities.py (iter_rows + standardize: product, units, dollars, place, side),
      price_side.py (analysis_default, side_labelled) and price_repair.py (reference band, repairs) with
      data/ref/chicago_benchmarks.csv (NBER/FRED monthly Chicago/NY benchmarks)
  scripts/queue.py is imported read-only for the decade screen state (era_status); nothing in the queue is changed.

  python3 scripts/dataset/build.py --queue QUEUE_FOLDER [--out DIR] [--upload] [--compare-panel rows.parquet]
writes DIR/<table>.parquet, DIR/<table>.csv.gz, DIR/summary_state_decade.csv, DIR/validation.json,
DIR/dataset_info.json and DIR/README.md (docs/DATASET.md + this build's counts); --upload puts DIR on the Hugging Face
dataset under market_local/dataset/v<date>/ and market_local/dataset/latest/ (add/overwrite under those paths only).
See docs/DATASET.md for every column.
"""
import argparse, collections, datetime as dt, gzip, json, math, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ.setdefault("QUEUE_ARCHIVE_CACHE_MB", "1500")    # one pass over the archive; it is ~80 MB compressed

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HF_REPO = "captgouda24/newspaper-ads-data"
HF_PREFIX = "market_local/dataset"
CHICAGO = ROOT / "data" / "ref" / "chicago_benchmarks.csv"
import years as YRS  # noqa: E402  (scripts/markets/years.py)
YEARS = (YRS.MARKET_YEAR_MIN, YRS.MARKET_YEAR_MAX)     # 1870-1922 until 2026-12-13; no lower bound since
STALE_DAYS, STALE_SHARE, STALE_MIN = 35, 0.9, 3
SPIKE, SPIKE_NB, SPIKE_DAYS = 0.20, 0.05, 42
SWAPS = (("3", "8"), ("6", "9"))
FACTOR10 = {"dropped_decimal", "decimal_shift", "cents_dollars"}
LAYERS = {"0": "screen sample", "1": "one issue per paper-year", "2": "quarterly", "3": "monthly",
          "4": "weekly fill, twice a month", "5": "weekly fill, other weeks", "9": "not in the monthly sample"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def git(*a, cwd=ROOT):
    try:
        return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception:
        return ""


# ------------------------------------------------------------------ small pure helpers (tested)

def issue_id(lccn, dateed, edition=None):
    """ML_<lccn>_<YYYYMMDD>e<edition> (scripts/queue.py _source_tid for market_local)."""
    ed = int(edition) if edition not in (None, "") else int(str(dateed)[8:] or 1)
    return f"ML_{lccn}_{str(dateed)[:8]}e{ed}"


def reader_model(who, notes):
    """The model that read an issue, from its done marker: the '(model, effort)' the codex lanes put in `who`, else the
    reading path in the notes ('path=single sonnet', 'path=lean ... opus'), else a model named in the notes. An issue
    whose page screen found no market region was not read by a model: 'none (screen: no market region)'."""
    who, notes = who or "", notes or ""
    m = re.search(r"\(([^()]*)\)\s*$", who)
    if m and "owner" not in m.group(1).lower():
        s = m.group(1).strip()
        s = re.sub(r"(?i)^gpt-6\.1 sol,? medium$", "GPT-6.1 Sol, medium", s)
        return s
    if re.search(r"regions? after the Haiku screen", notes) and "nothing to read" in notes:
        return "none (screen: no market region)"
    m = re.search(r"path=[^;]*?\b(sonnet|opus|haiku)\b", notes, re.I)
    if m:
        return "Claude " + m.group(1).capitalize()
    n2 = re.sub(r"(?i)haiku screen(ed)?", "", notes)
    m = re.search(r"(?i)\b(opus|sonnet|haiku)\b", n2)
    if m:
        return "Claude " + m.group(1).capitalize()
    m = re.search(r"(?i)\b(gpt-[\d.]+[- ](?:sol|terra|\w+)|gemini[ -]\d[\w ]*?|qwen[\w.-]*)\b", n2)
    if m:
        return m.group(1).strip()
    if "lanes.py claude" in notes or "owner" in who.lower():
        return "Claude (model not recorded)"
    if "lanes.py codex" in notes:
        return "GPT (codex lane, model not recorded)"
    return "unknown"


def reader_lane(notes):
    m = re.search(r"lanes\.py (\w+)", notes or "")
    if m:
        return m.group(1)
    m = re.search(r"\b(feeder|lean|agent)\b", notes or "")
    return m.group(1) if m else "other"


def _s(x):
    """str of a cell, '' for None / NaN / pd.NA"""
    return "" if x is None or (not isinstance(x, str) and pd.isna(x)) else str(x)


def norm_text(s):
    return re.sub(r"[^a-z0-9½¼¾⅛⅜⅝⅞@./$-]+", "", _s(s).lower())


def digit_swaps(text):
    """Texts with one 3<->8 or 6<->9 digit exchanged (worn type: notes/typos.md D2/D3)."""
    t, out = _s(text), []
    for i, ch in enumerate(t):
        for a, b in SWAPS:
            if ch in (a, b):
                out.append(t[:i] + (b if ch == a else a) + t[i + 1:])
    return out


def swap_explains(price_text, val, lo_nb, hi_nb, parse, typical, tol=SPIKE_NB):
    """True if some 3<->8 / 6<->9 swap of a spike's printed price brings it within tol of both neighbours.
    val: the spike's value (any unit); parse(text, typical) -> (lo, hi, flag); typical: the dollar scale for bare
    numbers (the row's own dollars)."""
    if not _s(price_text):
        return False
    lo0, hi0, _ = parse(_s(price_text), typical)
    if lo0 is None or not val or not lo_nb or not hi_nb:
        return False
    mid0 = (lo0 + hi0) / 2
    for alt in digit_swaps(price_text):
        lo, hi, _ = parse(alt, typical)
        if lo is None:
            continue
        v = val * ((lo + hi) / 2) / mid0
        if all(abs(math.log(v / x)) <= math.log(1 + tol) for x in (lo_nb, hi_nb)):
            return True
    return False


def flour_sack_suspect(product, unit_source, key_unit, v, ref):
    """Flour priced with no printed unit gets the barrel (196 lb); a price of a 49 or 98 lb sack then reads 2-4x low.
    Flag (never repair) a default-unit flour price at 0.15-0.65 of the barrel reference."""
    if _s(product) not in ("flour_wheat", "flour_rye", "flour_buckwheat") or _s(unit_source) != "default" \
            or _s(key_unit) != "bbl":
        return False
    try:
        r = float(v) / float(ref)
    except (TypeError, ValueError, ZeroDivisionError):
        return False
    return 0.15 <= r <= 0.65


def stale_shares(df):
    """For each (issue, report): the share of its priced rows (commodity, grade, price text) printed identically in
    the same paper's previous read issue with rows, at most STALE_DAYS earlier. df: issue, lccn, date, report,
    commodity_text, grade_text, price_text. Returns a DataFrame issue, report, prev_issue, stale_share, n_rows."""
    d = df[["issue", "lccn", "date", "report", "commodity_text", "grade_text", "price_text"]].copy()
    d["k"] = (d.commodity_text.map(norm_text) + "|" + d.grade_text.map(norm_text) + "|" + d.price_text.map(norm_text))
    issues = d.groupby("issue").agg(lccn=("lccn", "first"), date=("date", "first"), keys=("k", lambda s: set(s)))
    issues["t"] = pd.to_datetime(issues.date, errors="coerce")
    issues = issues.sort_values(["lccn", "t"])
    prev = {}
    for _, g in issues.groupby("lccn", sort=False):
        ids, ts = list(g.index), list(g.t)
        for i in range(1, len(ids)):
            if pd.notna(ts[i]) and pd.notna(ts[i - 1]) and 0 < (ts[i] - ts[i - 1]).days <= STALE_DAYS:
                prev[ids[i]] = ids[i - 1]
    rep = d.groupby(["issue", "report"]).k.agg(list).reset_index()
    pi, sh, nn = [], [], []
    for iss, ks in zip(rep.issue, rep.k):
        p = prev.get(iss)
        pi.append(p)
        nn.append(len(ks))
        sh.append(sum(k in issues.at[p, "keys"] for k in ks) / len(ks) if p and ks else np.nan)
    rep["prev_issue"], rep["stale_share"], rep["n_rows"] = pi, sh, nn
    return rep.drop(columns="k")


# reprinted old market reports ("Twenty-four Years Ago", "TWENTY-ONE YEARS AGO THIS WEEK", "Ravenna 43 Years Ago",
# a section "one year ago"): prices of an earlier year printed under the issue's date (rule of
# scripts/descriptive_regs/prep.py, claude/descriptive-regs, 2026-12-13)
YEARS_AGO_HEADING = re.compile(r"(?i)\byears? ago\b|\bago (?:this week|today)\b")
YEARS_AGO_SECTION = re.compile(r"(?i)\byears? ago\b")
DUP_MIN_ROWS, DUP_SHARE = 3, 0.9


def years_ago_reprint(heading, section):
    """True where the report's heading or section says it is an old report reprinted ('... years ago')."""
    h = pd.Series(heading).astype("string").fillna("").str.contains(YEARS_AGO_HEADING, regex=True)
    c = pd.Series(section).astype("string").fillna("").str.contains(YEARS_AGO_SECTION, regex=True)
    return (h | c).to_numpy(dtype=bool)


def duplicate_reports(df):
    """The same report transcribed twice in one issue (printed twice, or one report read on two pages). df: issue,
    page_seq, report, row, commodity_text, grade_text, price_text. A report with >= DUP_MIN_ROWS priced rows whose
    (commodity, grade, price text) keys are at least DUP_SHARE in an earlier report of the same issue (by page, then
    report number) duplicates it; the first copy is not flagged, so dropping flagged rows keeps one. Returns a
    DataFrame issue, report, duplicate_of_report (the earlier copy's report number) for the duplicates only."""
    out = []
    ok = df.price_text.notna() & (df.price_text.astype("string").str.strip() != "")
    # only issues with two or more reports of >= DUP_MIN_ROWS priced rows can hold a duplicate (keeps memory low)
    n = df.loc[ok].groupby(["issue", "report"]).size()
    n = n[n >= DUP_MIN_ROWS].reset_index()
    cand = set(n.issue[n.issue.duplicated(keep=False)])
    d = df.loc[ok & df.issue.isin(cand), ["issue", "page_seq", "report", "commodity_text", "grade_text", "price_text"]]
    if d.empty:
        return pd.DataFrame(columns=["issue", "report", "duplicate_of_report"])
    k = (d.commodity_text.map(norm_text) + "|" + d.grade_text.map(norm_text) + "|" + d.price_text.map(norm_text))
    d = d[["issue", "page_seq", "report"]].assign(k=k.values)
    g = d.groupby(["issue", "report"], sort=False)
    rep = g.page_seq.min().rename("page").to_frame().join(g.k.agg(list)).reset_index()
    rep["keys"] = [collections.Counter(x) for x in rep.k]
    rep["n"] = [len(x) for x in rep.k]
    rep = rep.drop(columns="k")
    rep = rep[rep.n >= DUP_MIN_ROWS]
    multi = rep.issue.map(rep.issue.value_counts()) > 1
    for iss, g in rep[multi].sort_values(["issue", "page", "report"]).groupby("issue", sort=False):
        kept = []          # (report, keys) of earlier reports that are not themselves duplicates
        for r, ks, n in zip(g.report, g["keys"], g.n):
            hit = None
            for r0, k0 in kept:
                if sum(min(c, k0.get(x, 0)) for x, c in ks.items()) / n >= DUP_SHARE:
                    hit = r0
                    break
            if hit is None:
                kept.append((r, ks))
            else:
                out.append((iss, r, hit))
    return pd.DataFrame(out, columns=["issue", "report", "duplicate_of_report"])


# ------------------------------------------------------------------ greenback era: currency basis and gold prices
# From January 1862 (banks suspended specie payments on 30 December 1861) to specie resumption on 1 January 1879,
# prices in the loyal states were quoted in greenbacks (legal-tender paper), which traded below gold. The monthly
# average price of $100 in gold, in greenbacks, New York (E. B. Elliott's averages, Mitchell 1908 Table 2:
# scripts/dataset/greenback_series.py, data/ref/greenback_gold_monthly.csv) turns a currency price into gold.
# The Pacific coast kept gold coin as its money through the war (California's Specific Contract Act, 1863): prices
# there are taken as gold. The Confederate states priced in Confederate notes from the war's start until the
# surrender (1861-04 .. 1865-05): flagged, never converted (no series here, and their value fell to nothing).
GOLD_SERIES = ROOT / "data" / "ref" / "greenback_gold_monthly.csv"
GREENBACK_ERA = ("1862-01", "1878-12")
CONFED_ERA = ("1861-04", "1865-05")
CONFED_STATES = {"VA", "NC", "SC", "GA", "FL", "AL", "MS", "LA", "TX", "AR", "TN"}
PACIFIC_GOLD_STATES = {"CA", "OR", "NV", "WA"}
STATE_ABBR = {"alabama": "AL", "arkansas": "AR", "california": "CA", "florida": "FL", "georgia": "GA",
              "louisiana": "LA", "mississippi": "MS", "nevada": "NV", "north carolina": "NC", "oregon": "OR",
              "south carolina": "SC", "tennessee": "TN", "texas": "TX", "virginia": "VA", "washington": "WA"}
# a mark printed with the price itself ("16¼@18 cents, gold", per_text "per lb. gold", "$1.10 currency")
_GOLD_ROW = re.compile(r"(?i)\b(?:gold|coin|specie)\b")
_CUR_ROW = re.compile(r"(?i)\b(?:currency|greenbacks?|legal[- ]tenders?)\b")     # not "paper": pins per paper
# a heading, section or reader's note that says the whole list is in gold or currency ("Prices in gold", "currency
# prices"); a bare "CURRENCY" heading (a misprint of "prices current") or "Gold" as a commodity does not count
_GOLD_LIST = re.compile(r"(?i)\b(?:in|for|payable in|quoted in|prices? in|at)\s+(?:gold|coin|specie)\b"
                        r"|\b(?:gold|coin|specie)\s+(?:prices?|basis|values?|rates?|quotations?)\b")
_CUR_LIST = re.compile(r"(?i)\b(?:in|for|payable in|quoted in|prices? in|at)\s+(?:currency|greenbacks?|paper)\b"
                       r"|\b(?:currency|greenback|paper)\s+(?:prices?|basis|values?|rates?|quotations?)\b")


def _mark(texts, gold_re, cur_re):
    g = any(bool(gold_re.search(t)) for t in texts)
    c = any(bool(cur_re.search(t)) for t in texts)
    return "both" if g and c else "gold" if g else "currency" if c else ""


def place_state(place_key, paper_state):
    """Two-letter state of the market quoted: place_key 'Town, ST', else the paper's state (name or abbreviation)."""
    m = re.search(r",\s*([A-Z]{2})\s*$", _s(place_key))
    if m:
        return m.group(1)
    st = _s(paper_state).strip()
    return st.upper() if len(st) == 2 else STATE_ABBR.get(st.lower(), st.upper()[:2] if not st else "")


def currency_basis(ym, state, price_text="", per_text="", section="", heading="", report_note=""):
    """(basis, source) of one price: basis 'currency' (greenbacks, at a discount to gold), 'gold' (gold, coin or
    specie, or any date outside the greenback era, when the dollar was on specie), 'confederate' (Confederate notes:
    not converted) or 'unknown' (no date, or the price's own text says both gold and currency). Precedence: a mark
    with the price (price_text, per_text), then the list (section, heading, the reader's report note), then the
    assumption for the date and place."""
    ym = _s(ym)[:7]
    if not re.match(r"^\d{4}-\d{2}$", ym):
        return "unknown", "no date"
    confed = state in CONFED_STATES and CONFED_ERA[0] <= ym <= CONFED_ERA[1]
    if not confed and not (GREENBACK_ERA[0] <= ym <= GREENBACK_ERA[1]):
        return "gold", ("specie standard (before the greenbacks)" if ym < GREENBACK_ERA[0]
                        else "specie standard (after resumption, 1879)")
    row = _mark([_s(price_text), _s(per_text)], _GOLD_ROW, _CUR_ROW)
    lst = "" if row else _mark([_s(section), _s(heading), _s(report_note)], _GOLD_LIST, _CUR_LIST)
    m, where = (row, "price text") if row else (lst, "list heading/section/note")
    if m == "both":
        return "unknown", f"{where}: both gold and currency"
    if m == "gold":
        return "gold", f"{where}: gold"
    if confed:          # 'currency' in the Confederacy is Confederate notes as much as greenbacks: never converted
        return "confederate", "assumed: Confederate state 1861-04..1865-05" + (f" ({where}: currency)" if m else "")
    if m == "currency":
        return "currency", f"{where}: currency"
    if state in PACIFIC_GOLD_STATES:
        return "gold", "assumed: Pacific coast gold basis 1862-1878"
    return "currency", "assumed: greenback era 1862-01..1878-12"


def gold_series(path=None):
    """{'YYYY-MM': currency price of $100 in gold} for 1862-01..1878-12."""
    g = pd.read_csv(path or GOLD_SERIES, dtype={"ym": str})
    return dict(zip(g.ym, g.gold_premium.astype(float)))


def add_gold_columns(p, gold=None):
    """price_currency_basis(_source), gold_premium, price_gold and chicago_usd_gold on the finished price table
    (columns date, paper_state, place_key, price_text, per_text, section, heading, report_note, price_std_best,
    chicago_usd). gold_premium: the month's currency price of $100 in gold (1862-01..1878-12, else empty);
    price_gold = price_std_best * 100 / gold_premium for currency rows, = price_std_best for gold rows, empty for
    confederate and unknown rows. chicago_usd_gold: the Chicago/NY benchmark (NBER Macrohistory: Chicago Board of
    Trade cash prices, quoted in currency) on the same gold basis, so price_gold / chicago_usd_gold is a ratio of two
    gold prices in every year."""
    gold = gold if gold is not None else gold_series()
    ym = p["date"].astype("string").fillna("").str[:7]
    col = lambda c: p[c].astype(object).where(p[c].notna(), "") if c in p else pd.Series("", index=p.index)  # noqa
    st = [place_state(a, b) for a, b in zip(col("place_key"), col("paper_state"))]
    bs = [currency_basis(*z) for z in zip(ym, st, col("price_text"), col("per_text"), col("section"),
                                           col("heading"), col("report_note"))]
    p["price_currency_basis"] = pd.Series([b[0] for b in bs], index=p.index, dtype="string")
    p["price_currency_basis_source"] = pd.Series([b[1] for b in bs], index=p.index, dtype="string")
    gp = ym.map(gold).astype(float)
    p["gold_premium"] = gp
    f = np.where(p.price_currency_basis.eq("currency"), 100.0 / gp,
                 np.where(p.price_currency_basis.eq("gold"), 1.0, np.nan))
    p["price_gold"] = pd.to_numeric(p.price_std_best, errors="coerce") * f
    if "chicago_usd" in p:
        p["chicago_usd_gold"] = pd.to_numeric(p.chicago_usd, errors="coerce") * np.where(gp.notna(), 100.0 / gp, 1.0)
    return p


# ------------------------------------------------------------------ inputs

def load_queue_module(queue):
    import importlib.util
    os.environ["QUEUE_WORKTREE"] = str(queue)
    spec = importlib.util.spec_from_file_location("newspaper_queue_ro", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    sys.modules["newspaper_queue_ro"] = q
    spec.loader.exec_module(q)
    return q


def read_index(path, cols=None):
    return pd.read_csv(path, sep="\t", dtype=str, usecols=cols, keep_default_na=False)


PORTAL_TITLES = ROOT / "data/portal/reading_titles.csv"     # portal papers (scripts/portal/reading_stage.py)


def portal_titles(queue=None):
    """The portal (county-archive) papers in ca_titles.csv's columns: data/portal/reading_titles.csv (town from the
    reading stage's paper_town() / unt_place(), county and coordinates from the GNIS gazetteer), plus any paper of the
    queue's tasks/sources/titles/portal*_titles.json not in it yet, placed the same way."""
    cols = ["lccn", "title", "state", "city", "county", "lat", "lon", "language", "first_issue", "last_issue", "site"]
    t = (pd.read_csv(PORTAL_TITLES, dtype=str, keep_default_na=False) if PORTAL_TITLES.exists()
         else pd.DataFrame(columns=cols))
    qjs = sorted((Path(queue) / "tasks/sources/titles").glob("portal*_titles.json")) if queue else []
    missing = {}
    for qj in qjs:          # portal_titles.json (Nebraska), portal_unt_titles.json (Texas, Oklahoma)
        missing.update({k: v for k, v in json.loads(qj.read_text(encoding="utf-8")).items()
                        if k.lower() not in set(t.lccn.str.lower())})
    if missing:
        import importlib.util
        spec = importlib.util.spec_from_file_location("portal_reading_stage",
                                                      ROOT / "scripts" / "portal" / "reading_stage.py")
        RS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(RS)
        gz = RS.gazetteer()
        add = []
        for k, v in missing.items():
            town, g = (RS.unt_place(v.get("city", ""), "", v.get("state", "")) if v.get("site") in RS.UNT_SITES
                       else RS.paper_town(v, gz))
            add.append({"lccn": k, "title": v.get("title", ""), "state": v.get("state", ""),
                        "city": town.lower(), "county": (g.get("county") or "").lower(),
                        "lat": g.get("lat", ""), "lon": g.get("lon", ""), "language": "English",
                        "first_issue": "", "last_issue": "", "site": v.get("site", "")})
        t = pd.concat([t, pd.DataFrame(add)], ignore_index=True)
    for c in cols:
        if c not in t:
            t[c] = ""
    return t[cols]


# ------------------------------------------------------------------ the Ord Quiz (its own source, notes/ord_quiz.md)
# A single title read outside the queue: the Ord Market lists were located from tesseract OCR of the Ord Township
# Library's scans, cropped (private dataset) and transcribed by eye into data/portal/ord_quiz/quotes.csv. No LCCN was
# found for the Quiz in data/raw/ca_titles.csv or the portal title lists, so it has the stable id "ordquiz".
ORD_QUOTES = ROOT / "data/portal/ord_quiz/quotes.csv"
ORD_ISSUES = ROOT / "data/portal/ord_quiz/issues_v2.csv"
ORD_LCCN, ORD_SOURCE, ORD_TITLE = "ordquiz", "ord_quiz", "The Ord Quiz"
ORD_READER = ("ord_quiz crop transcription (Claude, by eye from crops)", "ord_quiz quotes.csv; notes/ord_quiz.md")
GAZ = ROOT / "data/national/gazetteer_gnis_us.csv.gz"


def ord_place():
    """Ord, Valley County, NE from the GNIS gazetteer the market-place lookup uses: (lat, lon), or (None, None)."""
    try:
        g = pd.read_csv(GAZ, dtype=str, usecols=["name", "state", "county", "lat", "lon"])
        g = g[(g.name == "Ord") & (g.state == "NE") & (g.county == "Valley")]
        if len(g):
            return float(g.lat.iloc[0]), float(g.lon.iloc[0])
    except (OSError, ValueError, KeyError):
        pass
    return None, None


def ord_paper_row():
    """The Quiz in ca_titles.csv's columns (plus source)."""
    la, lo = ord_place()
    q = ord_quotes()
    d = sorted(x for x in q.date if x) if len(q) else []
    return {"lccn": ORD_LCCN, "title": ORD_TITLE, "state": "Nebraska", "city": "ord", "county": "valley",
            "lat": "" if la is None else str(la), "lon": "" if lo is None else str(lo), "language": "English",
            "first_issue": d[0] if d else "", "last_issue": d[-1] if d else "", "source": ORD_SOURCE}


def ord_quotes(path=None):
    """quotes.csv with the date in use (issue_date_final, else issue_date; '' when undated) as `date`."""
    path = Path(path or ORD_QUOTES)
    if not path.exists():
        return pd.DataFrame(columns=["crop_path", "date"])
    q = pd.read_csv(path, dtype=str, keep_default_na=False)
    fin = q["issue_date_final"] if "issue_date_final" in q else pd.Series("", index=q.index)
    q["date"] = fin.where(fin != "", q.issue_date)
    q.loc[~q.date.str.match(r"^\d{4}-\d{2}-\d{2}$"), "date"] = ""
    return q


def ord_register_paper(MPL=None):
    """Make the market-place lookup know the Quiz (town Ord, NE), so 'Ord' resolves to the paper's own town."""
    if MPL is None:
        import market_place_lookup as MPL
    la, lo = ord_place()
    if la is None:
        return
    if MPL._LOOKUP is None:
        MPL._LOOKUP = MPL.Lookup()
    MPL._LOOKUP.papers[ORD_LCCN] = dict(town="ord", state="NE", ll=(la, lo), county="valley")
    MPL.paper_ll("")                      # fill the cache first, then add the Quiz
    MPL._PAPERS[ORD_LCCN] = ("ord", "Nebraska", (la, lo))


def ord_issue_rows(C, path=None):
    """The Quiz's transcribed lists as flattened rows (the fields of commodities.iter_rows, before standardize): one
    report per crop, issue ML_ordquiz_<date>e1 (date = issue_date_final); a second crop of the same date is report 1.
    Re-scans of a page already transcribed (duplicate_scan_of set) and undated crops are left out. -> (rows, {task id:
    (schema, reports, reports with rows, rows, False)})"""
    import price_side
    q = ord_quotes(path)
    q = q[(q.date != "") & (q["duplicate_scan_of"] == "" if "duplicate_scan_of" in q else True)]
    if not len(q):
        return [], {}
    try:
        ord_register_paper()
    except Exception as e:      # the rows keep an unplaced 'home' key
        log("ord_quiz: market-place lookup not available:", e)
    out, facts = [], {}
    nrep = collections.Counter()
    for crop, g in q.groupby("crop_path", sort=False):
        date = g.date.iloc[0]
        tid = issue_id(ORD_LCCN, date.replace("-", "") + "01")
        ri = nrep[tid]
        nrep[tid] += 1
        heading = g.heading.iloc[0]
        rep = {"heading": heading, "market_place": "Ord", "date_text": g.date_text.iloc[0], "rows": []}
        pl = C.place_of("Ord", ORD_LCCN, heading)
        where = {"schema": ORD_SOURCE, "place_key": C.place_key(pl, "Ord", ORD_LCCN), "place_tier": pl.get("tier", ""),
                 "place_miles": pl.get("miles"), "place_lat": pl.get("lat"), "place_lon": pl.get("lon"),
                 "place_terminal": pl.get("terminal")}
        rows, prev = [], None
        for k, (_, w) in enumerate(g.sort_values("row", key=lambda s: pd.to_numeric(s, errors="coerce")).iterrows()):
            if not w.commodity_text.strip():      # 'no Ord market list in crop'
                continue
            c = C.classify_name(w.commodity_text, w.section)
            if c["matched_by"] == "ditto" and prev:
                c = {**{f: prev[f] for f in C.FIELDS}, "matched_by": "ditto"}
            if c["product"]:
                prev = c
            leg = w.legible.strip()
            rows.append({"task_id": tid, "issue": tid, "reading": "first", "lccn": ORD_LCCN, "date": date,
                         "page_seq": int(w.page) if str(w.page).isdigit() else None, "report": ri, "row": len(rows),
                         "heading": heading, "market_place": "Ord", "section": w.section,
                         "commodity_text": w.commodity_text, "grade_text": w.grade_text, "price_text": w.price_text,
                         "per_text": w.per_text, "side": w.side, "legible": (leg == "1") if leg in ("0", "1") else None,
                         **where, **c})
        rep["rows"] = rows
        price_side.assign_report(rep, rows)
        out += rows
        f = facts.get(tid, (ORD_SOURCE, 0, 0, 0, False))
        facts[tid] = (ORD_SOURCE, f[1] + 1, f[2] + bool(rows), f[3] + len(rows), False)
    return out, facts


def ord_coverage(cov_cols_src):
    """One coverage row per Ord issue: the issues of issues_v2.csv (their dates on the publication weekday of the year:
    1907 was a Thursday paper, Tuesdays and Fridays in April-May 1907) plus the dates of the transcribed lists."""
    dates = set()
    if ORD_ISSUES.exists():
        iv = pd.read_csv(ORD_ISSUES, dtype=str, keep_default_na=False)
        for d in iv.issue_date[iv.issue_date != ""]:
            x = dt.date.fromisoformat(d)
            if x.year == 1907 and not (dt.date(1907, 4, 2) <= x <= dt.date(1907, 5, 28)) and x.weekday() == 4:
                x -= dt.timedelta(days=1)
            dates.add(x.isoformat())
    q = ord_quotes()
    dates |= set(q.date[q.date != ""])
    return pd.DataFrame({"date": sorted(dates), "lccn": ORD_LCCN, "edition": "1", "n_pages": "", "batch": "",
                         "dateed": [d.replace("-", "") + "01" for d in sorted(dates)], "era": "", "screen": "",
                         "month_rank": "", "layer": "", "in_scope": True, "source": cov_cols_src})


def load_papers(queue=None):
    import market_place_lookup as MPL
    t = pd.read_csv(ROOT / "data/raw/ca_titles.csv", dtype=str, keep_default_na=False).assign(source="ca")
    pt = portal_titles(queue)
    t = pd.concat([t, pt.assign(source=pt.site.where(pt.site != "", "portal")).drop(columns="site"),
                   pd.DataFrame([ord_paper_row()])], ignore_index=True).fillna("")
    t = t.assign(lccn=t.lccn.str.lower()).drop_duplicates("lccn")      # LCCNs are case-insensitive (SN85034438)
    fx = pd.read_csv(ROOT / "data/ref/ca_title_coord_fixes.csv", dtype=str, keep_default_na=False)
    fx = fx.assign(lccn=fx.lccn.str.lower())
    fx = fx.drop_duplicates("lccn").set_index("lccn")
    p = pd.DataFrame({"lccn": t.lccn, "title": t.title, "state": t.state, "source": t.source,
                      "state_abbr": t.state.str.lower().map(MPL.ABBR), "town_loc": t.city, "county_loc": t.county,
                      "lat_loc": pd.to_numeric(t.lat, errors="coerce"), "lon_loc": pd.to_numeric(t.lon, errors="coerce"),
                      "language": t.language, "loc_first_issue": t.first_issue, "loc_last_issue": t.last_issue})
    p = p.set_index("lccn")
    p["coord_fixed"] = p.index.isin(fx.index)
    p["town"] = p.town_loc.str.title()
    p["county"] = p.county_loc.str.title()
    p["lat"], p["lon"] = p.lat_loc, p.lon_loc
    f = fx.reindex(p.index)
    m = p.coord_fixed
    p.loc[m, "town"] = f.loc[m, "town"]
    p.loc[m, "county"] = f.loc[m, "county"].where(f.loc[m, "county"] != "", p.loc[m, "county"])
    p.loc[m, "lat"] = pd.to_numeric(f.loc[m, "lat"], errors="coerce")
    p.loc[m, "lon"] = pd.to_numeric(f.loc[m, "lon"], errors="coerce")
    p["coord_fix_source"] = f.source.where(m, "")
    return p.reset_index()


def rail_match(papers):
    """Nearest GNIS place of the paper's town name in its state within 25 km (else none): railroad arrival bracket."""
    f = ROOT / "data/national/town_rail_arrival.csv.gz"
    if not f.exists():
        return pd.DataFrame(index=papers.lccn)
    r = pd.read_csv(f, dtype={"gnis_id": str}, usecols=["gnis_id", "name", "state", "county", "lat", "lon",
                                                         "earliest_year_lower", "earliest_year_upper", "exact",
                                                         "second_rr_year_lower", "second_rr_year_upper"])
    r["key"] = r.name.str.lower().str.replace(r"^(st|ste)\.? ", "saint ", regex=True).str.replace(r"[^a-z]", "",
                                                                                                    regex=True)
    by = {k: g for k, g in r.groupby(["state", "key"])}
    out = []
    for lccn, town, st, la, lo in zip(papers.lccn, papers.town, papers.state_abbr, papers.lat, papers.lon):
        k = re.sub(r"[^a-z]", "", re.sub(r"^(st|ste)\.? ", "saint ", str(town or "").lower()))
        g = by.get((st, k))
        row = {"lccn": lccn}
        if g is not None and pd.notna(la):
            d = 6371 * np.sqrt(np.radians(g.lat - la) ** 2 + (np.cos(np.radians(la)) * np.radians(g.lon - lo)) ** 2)
            i = int(np.argmin(d.values))
            if d.values[i] <= 25:
                b = g.iloc[i]
                row.update(rail_gnis_id=b.gnis_id, rail_match_km=round(float(d.values[i]), 2),
                           rail_first_year_lower=b.earliest_year_lower, rail_first_year_upper=b.earliest_year_upper,
                           rail_first_exact=b.exact, rail_second_year_lower=b.second_rr_year_lower,
                           rail_second_year_upper=b.second_rr_year_upper)
        out.append(row)
    return pd.DataFrame(out).set_index("lccn")


def read_done(queue, C):
    d = C.queue_view_path(Path(queue) / "done")
    ps = sorted(d.glob("ML_*.json"))
    out = {}
    for p, t in zip(ps, C.read_many(ps)):
        try:
            j = json.loads(t)
        except (TypeError, ValueError):
            continue
        out[p.name[:-5]] = (j.get("done_at") or "", j.get("who") or "", j.get("notes") or "")
    return out


def issue_facts(queue, C):
    """{task id: (schema, n local reports, n local reports with rows, n local rows, has distant report)}."""
    out = {}
    for tid, d in C.iter_results(Path(queue) / "results" / "market_local"):
        reps = [r for r in d.get("reports") or [] if r.get("report_type") != "securities"]   # stubs: no market
        loc = [r for r in reps if not r.get("distant")]
        out[tid] = (d.get("schema") or "", len(loc), sum(1 for r in loc if r.get("rows")),
                    sum(len(r.get("rows") or []) for r in loc), any(r.get("distant") for r in reps))
    return out


# ------------------------------------------------------------------ the price rows

def flatten(queue, path, C, ord_rows=None):
    n = collections.Counter()
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        import csv
        w = csv.DictWriter(f, fieldnames=C.COLS, extrasaction="ignore")
        w.writeheader()
        for r in C.iter_rows(Path(queue) / "results" / "market_local"):
            C.standardize(r)
            w.writerow(r)
            n[r["reading"]] += 1
        for r in ord_rows or []:          # the Ord Quiz (own source): same standardize
            C.standardize(r)
            w.writerow(r)
            n["first_ord_quiz"] += 1
    return dict(n)


def spikes_and_swaps(p, C):
    """spike: the quote is >20% from both neighbours in its paper's own series (paper x place x product x variety x
    grade x form x unit x k-th listing), each within 42 days, both on the same side, neighbours within 5% of each other
    (notes/typos.md B). digit_swap_suspect: a spike that a 3<->8 or 6<->9 exchange in the printed price explains."""
    val = np.where(p.in_band, p.v, np.nan)
    rep = p.repaired_std.notna() & p.repair_confidence.isin(["high", "medium"])
    val = np.where(rep, p.repaired_std, val)
    r = p.assign(val=val)[["issue", "lccn", "place_key", "market_place", "product", "variety", "grade", "form",
                           "key_unit", "page_seq", "report", "row", "date", "val", "price_text", "usd"]].copy()
    r = r[pd.notna(r.val) & (r.val > 0) & r["product"].notna()]
    r["dt"] = pd.to_datetime(r.date, errors="coerce")
    r = r[r.dt.notna()]
    r["place"] = r.place_key.fillna(r.market_place).fillna("")
    for c in ("variety", "grade", "form", "key_unit"):
        r[c] = r[c].fillna("")
    skey = ["lccn", "place", "product", "variety", "grade", "form", "key_unit"]
    r = r.sort_values(["issue", "page_seq", "report", "row"])
    r["occ"] = r.groupby(["issue"] + skey).cumcount()
    skey.append("occ")
    r = r.sort_values(skey + ["dt"])
    g = r.groupby(skey, sort=False)
    lp, ln = np.log(g.val.shift(1)), np.log(g.val.shift(-1))
    dp, dn = (r.dt - g.dt.shift(1)).dt.days, (g.dt.shift(-1) - r.dt).dt.days
    elig = (dp <= SPIKE_DAYS) & (dn <= SPIKE_DAYS) & (dp > 0) & (dn > 0)
    lv = np.log(r.val)
    a, b, nb = lv - lp, lv - ln, (ln - lp).abs()
    big = math.log(1 + SPIKE)
    spike = elig & (nb <= math.log(1 + SPIKE_NB)) & (((a > big) & (b > big)) | ((a < -big) & (b < -big)))
    r["spike"] = spike
    s = r[spike]
    sw = [swap_explains(t, v, math.exp(x), math.exp(y), C.parse_price, u)
          for t, v, x, y, u in zip(s.price_text, s.val, lp[spike], ln[spike], s.usd)]
    r["swap"] = False
    r.loc[s.index, "swap"] = sw
    return r.spike.reindex(p.index, fill_value=False), r.swap.reindex(p.index, fill_value=False)


KEY = ["task_id", "report", "row"]
SLIM = KEY + ["issue", "reading", "lccn", "date", "commodity_text", "grade_text", "price_text", "product", "unit",
              "unit_qty", "usd", "price_flag"]
REPAIR_COLS = ["key_unit", "f_key", "v", "year", "decade", "chi", "ref_ext", "ref_src", "dev", "tol", "in_scope",
               "in_band", "ref_town", "ref_issue", "repair_type", "repaired_std", "repair_confidence", "repair_note",
               "repaired_unit", "repaired_value", "check_usd", "check_price_text", "has_check_issue"]
TEXT = ["task_id", "issue", "heading", "market_place", "place_key", "section", "commodity_text", "grade_text",
        "price_text", "per_text", "price_side_cue", "lccn", "date"]
NUM = ["page_seq", "report", "row", "place_miles", "place_lat", "place_lon", "unit_qty", "usd_lo", "usd_hi", "usd"]


def read_rows(flat):
    """The flattened rows of the readings in use (reading == first), with compact dtypes."""
    import csv
    with gzip.open(flat, "rt", encoding="utf-8") as f:
        cols = next(csv.reader(f))
    dt_ = {c: ("float64" if c in NUM else "string[pyarrow]") for c in cols}
    dt_["report"] = dt_["row"] = "int64"
    p = pd.read_csv(flat, dtype=dt_)
    p = p[p.reading == "first"].reset_index(drop=True)
    return p


def build_prices(flat, C, papers, done):
    import price_repair as PR
    import price_side as PS
    import gc
    # price_repair on a slim copy (only the columns it reads): the full rows in memory twice do not fit in 8 GB
    cache = Path(flat).with_name("repair.parquet")
    if cache.exists():
        r = pd.read_parquet(cache)
    else:
        slim = Path(flat).with_name("rows_slim.csv")
        pd.read_csv(flat, usecols=SLIM, dtype=str, keep_default_na=False, na_values=[""]).to_csv(slim, index=False)
        gc.collect()
        log("price_repair: reference band and repairs ...")
        r = PR.run(argparse.Namespace(prices=str(slim), chicago=str(CHICAGO)))
        r = r[KEY + [c for c in REPAIR_COLS if c in r]]
        for c in r.columns:
            if r[c].dtype == object:
                r[c] = r[c].astype("string[pyarrow]")
        gc.collect()
        slim.unlink()
        r.to_parquet(cache, index=False)
    log("repair done", len(r))
    p = read_rows(flat)
    p = p.merge(r, on=KEY, how="left", validate="one_to_one")
    del r
    gc.collect()
    log("rows with repair columns", len(p))
    side = p[["good_class", "price_side", "price_side_conf", "price_side_source", "product"]].astype(object)
    side = side.where(side.notna(), None).to_dict("records")
    p["analysis_default"] = np.array([PS.analysis_default(r) for r in side], dtype="int8")
    p["side_labelled"] = np.array([bool(PS.side_labelled(r)) for r in side])
    del side
    log("flags ...")
    p["flag_guessed_digit"] = p.price_flag.eq("guessed")
    p["flag_illegible"] = p.price_flag.eq("illegible") | p.repair_type.isin(["illegible", "illegible_digit"])
    p["flag_missing_print"] = p.repair_type.eq("missing_print")
    p["flag_legible_0"] = p.legible.astype(str).str.strip().str.lower().isin(["false", "0"])
    p["in_band"] = p.in_band.fillna(False).astype(bool)
    p["flag_out_of_band"] = p.ref_ext.notna() & p.v.notna() & ~p.in_band
    rep_ok = p.repaired_std.notna()
    p["flag_repaired_factor10"] = rep_ok & p.repair_type.isin(FACTOR10)
    p["flag_repaired_unit"] = rep_ok & p.repair_type.fillna("").str.startswith("unit_")
    p["flag_repaired_other"] = rep_ok & ~p.flag_repaired_factor10 & ~p.flag_repaired_unit
    p["flag_flour_sack_suspect"] = [flour_sack_suspect(*z) for z in
                                    zip(p["product"], p.unit_source, p.key_unit, p.v, p.ref_ext)]
    p["flag_spike"], p["flag_digit_swap_suspect"] = spikes_and_swaps(p, C)
    st = stale_shares(p[p.price_text.notna()])
    p = p.merge(st[["issue", "report", "prev_issue", "stale_share"]], on=["issue", "report"], how="left")
    p["flag_stale_reprint"] = (p.stale_share >= STALE_SHARE) & p.issue.map(
        st.groupby("issue").n_rows.sum()).ge(STALE_MIN)
    p["flag_years_ago_reprint"] = years_ago_reprint(p.heading, p.section)
    du = duplicate_reports(p).set_index(["issue", "report"]).duplicate_of_report
    p["duplicate_of_report"] = pd.Series(pd.MultiIndex.from_arrays([p.issue.astype(object), p.report]).map(du),
                                         index=p.index).astype("Int64")
    p["flag_duplicate_report"] = p.duplicate_of_report.notna()
    p["flag_check_disagrees"] = p.check_usd.notna() & p.usd.notna() & (
        (p.check_usd - p.usd).abs() > 0.005 * p.usd.abs().clip(lower=0.01))
    for c in [c for c in p.columns if c.startswith("flag_")]:
        p[c] = p[c].fillna(False).astype(bool)
    # best value in the standard unit: as parsed, or the high/medium repair
    good_rep = (rep_ok & p.repair_confidence.isin(["high", "medium"])).fillna(False).astype(bool)
    p["price_std_best"] = np.where(good_rep, p.repaired_std, p.v)
    p["price_std_best_source"] = np.where(good_rep, "repaired_" + p.repair_confidence.astype(object).astype(str),
                                          np.where(p.v.notna(), "as_parsed", ""))
    # reader of the reading in use
    rd = {k: (v[0], reader_model(v[1], v[2]), reader_lane(v[2])) for k, v in done.items()}
    tri = p.task_id.map(rd)
    p["date_read"] = tri.map(lambda x: x[0] if isinstance(x, tuple) else None)
    p["reader_model"] = tri.map(lambda x: x[1] if isinstance(x, tuple) else "unknown")
    p["reader_lane"] = tri.map(lambda x: x[2] if isinstance(x, tuple) else "")
    return attach_paper(p, papers)


def attach_paper(p, papers):
    """paper_title/state/town/county/lat/lon of each row's lccn (CA and portal papers alike)."""
    pp = papers.set_index("lccn")
    for a, b in (("source", "source"), ("paper_title", "title"), ("paper_state", "state"), ("paper_town", "town"),
                 ("paper_county", "county"), ("paper_lat", "lat"), ("paper_lon", "lon")):
        p[a] = p.lccn.str.lower().map(pp[b])
    return p


PRICE_COLS = [
    ("quote_id", "issue_id:report:row, unique"), ("issue_id", ""), ("task_id", ""), ("reading", ""), ("schema", ""),
    ("lccn", ""), ("source", "ca, portal site (adv, unl, ...) or ord_quiz (papers.source)"), ("paper_title", ""),
    ("paper_town", ""), ("paper_county", ""), ("paper_state", ""),
    ("paper_lat", ""), ("paper_lon", ""), ("date", ""), ("year", ""), ("decade", ""), ("page_seq", ""), ("report", ""),
    ("row", ""), ("heading", ""), ("market_place", ""), ("place_key", ""), ("place_tier", ""), ("place_miles", ""),
    ("place_lat", ""), ("place_lon", ""), ("place_terminal", ""), ("section", ""), ("commodity_text", ""),
    ("grade_text", ""), ("price_text", ""), ("per_text", ""), ("side_printed", ""), ("legible", ""),
    ("product", ""), ("family", ""), ("group", ""), ("matched_by", ""), ("variety", ""), ("form", ""), ("grade", ""),
    ("crop", ""), ("channel", ""), ("unit", ""), ("unit_qty", ""), ("unit_source", ""), ("usd_lo", ""), ("usd_hi", ""),
    ("usd", ""), ("price_flag", ""), ("price_check", ""), ("unit_std", ""), ("factor_to_std", ""), ("price_std", ""),
    ("ref_ext", ""), ("ref_src", ""), ("dev_log10", ""), ("tol_log10", ""), ("in_scope", ""), ("in_band", ""),
    ("ref_town", ""), ("ref_issue", ""), ("chicago_usd", ""), ("repair_type", ""), ("repair_confidence", ""),
    ("repaired_value", ""), ("repaired_unit", ""), ("repaired_std", ""), ("repair_note", ""), ("price_std_best", ""),
    ("price_std_best_source", ""), ("good_class", ""), ("price_side", ""), ("price_side_source", ""),
    ("price_side_conf", ""), ("price_side_level", ""), ("price_side_cue", ""), ("price_side_flag", ""),
    ("side_labelled", ""), ("analysis_default", ""), ("flag_guessed_digit", ""), ("flag_illegible", ""),
    ("flag_legible_0", "the reader marked the line not fully legible (legible = 0)"), ("flag_missing_print", ""),
    ("flag_out_of_band", ""), ("flag_repaired_factor10", ""), ("flag_repaired_unit", ""),
    ("flag_repaired_other", ""), ("flag_flour_sack_suspect", ""), ("flag_spike", ""), ("flag_digit_swap_suspect", ""),
    ("flag_stale_reprint", ""), ("stale_share", ""), ("prev_issue", ""), ("flag_years_ago_reprint", ""),
    ("flag_duplicate_report", ""), ("duplicate_of_report", ""), ("has_check_reading", ""),
    ("check_price_text", ""), ("check_usd", ""), ("flag_check_disagrees", ""), ("reader_model", ""),
    ("reader_lane", ""), ("date_read", ""), ("report_note", "the reader's note on the report"),
    ("price_currency_basis", "currency / gold / confederate / unknown (greenback era 1862-1878: docs/DATASET.md)"),
    ("price_currency_basis_source", ""), ("gold_premium", "currency price of $100 in gold, month average"),
    ("price_gold", "price_std_best on a gold basis"), ("chicago_usd_gold", "chicago_usd on a gold basis")]
RENAME = {"issue": "issue_id", "side": "side_printed", "key_unit": "unit_std", "f_key": "factor_to_std",
          "v": "price_std", "dev": "dev_log10", "tol": "tol_log10", "chi": "chicago_usd",
          "has_check_issue": "has_check_reading"}


def finish_prices(p):
    p = p.rename(columns=RENAME)
    p["quote_id"] = p.issue_id + ":" + p.report.astype(str) + ":" + p.row.astype(str)
    if "report_note" not in p:
        p["report_note"] = pd.Series(pd.NA, index=p.index, dtype="string")
    p = add_gold_columns(p)
    return p[[c for c, _ in PRICE_COLS]]


# ------------------------------------------------------------------ coverage and papers

def build_coverage(queue, eras, stuck, done, facts, sup, prices, papers):
    src_dir = Path(queue) / "tasks" / "sources"
    log("coverage: indexes ...")
    allca = read_index(src_dir / "index_all_ca_1850_1922.tsv.gz", ["date", "lccn", "edition", "n_pages", "batch",
                                                                   "dateed"])
    allca = allca[(allca.date >= f"{YEARS[0]}") & (allca.date < f"{YEARS[1] + 1}")]
    ml = read_index(src_dir / "index_markets_local.tsv.gz", ["lccn", "dateed", "era", "screen", "month_rank", "layer",
                                                             "dist_mi", "tier", "band"])
    dups = {"all_ca_duplicate_issue_rows": int(allca.duplicated(["lccn", "dateed"]).sum()),
            "market_index_duplicate_issue_rows": int(ml.duplicated(["lccn", "dateed"]).sum())}
    allca = allca.drop_duplicates(["lccn", "dateed"])
    ml = ml.drop_duplicates(["lccn", "dateed"])
    ml["in_scope"] = True
    cov = allca.merge(ml, on=["lccn", "dateed"], how="outer", indicator=True)
    extra = int((cov._merge == "right_only").sum())
    cov["source"] = "ca"
    # the portal (county-archive) issues: every issue of the portal source's index (its own scope, 1865-1922)
    pidx = sorted(src_dir.glob("index_markets_portal*.tsv.gz"))     # Nebraska (adv, unl); Texas, Oklahoma (_unt)
    if pidx:
        po = pd.concat([read_index(f, ["date", "lccn", "edition", "n_pages", "batch", "dateed", "era", "screen",
                                       "month_rank", "layer"]) for f in pidx], ignore_index=True)
        dups["portal_index_duplicate_issue_rows"] = int(po.duplicated(["lccn", "dateed"]).sum())
        po = po.drop_duplicates(["lccn", "dateed"])
        po = po[~po.lccn.isin(set(cov.lccn))]
        cov = pd.concat([cov, po.assign(in_scope=True, source="portal")], ignore_index=True)
    oc = ord_coverage(ORD_SOURCE)
    if len(oc):
        cov = pd.concat([cov, oc[~oc.lccn.isin(set(cov.lccn))]], ignore_index=True)
    cov["in_scope"] = cov.in_scope.fillna(False).astype(bool)
    cov["issue_id"] = [issue_id(l, d, e if isinstance(e, str) and e else None)
                       for l, d, e in zip(cov.lccn, cov.dateed, cov.edition)]
    cov["date"] = cov.date.fillna(cov.dateed.str[:4] + "-" + cov.dateed.str[4:6] + "-" + cov.dateed.str[6:8])
    scope_lccn = set(ml.lccn) | set(cov.lccn[cov.source.isin(["portal", ORD_SOURCE])])
    cov["market_city_paper"] = ~cov.lccn.isin(scope_lccn)
    nc = pd.read_csv(ROOT / "data/markets/noncommercial_papers.csv", dtype=str)
    cov["noncommercial"] = cov.lccn.str.lower().isin(set(nc.lccn.str.lower()))
    pp = papers.set_index("lccn")
    cov["state"] = cov.lccn.str.lower().map(pp.state)
    cov["town"] = cov.lccn.str.lower().map(pp.town)
    cov["year"] = cov.date.str[:4].astype(int)
    cov["decade"] = cov.year // 10 * 10
    cov["sample_layer"] = cov.layer.replace("", np.nan)
    cov["sample_layer_label"] = cov.sample_layer.map(LAYERS).where(
        cov.sample_layer.notna() | ~cov.in_scope,
        np.where(cov.month_rank.astype(str).isin(["0", "1", "2"]), "monthly sample (non-focus state)",
                 np.where(cov.screen.eq("1"), "screen sample (non-focus state)", "not in the monthly sample (non-focus state)")))
    cov["screen_sample"] = cov.screen.eq("1")
    cov["month_rank"] = pd.to_numeric(cov.month_rank.replace("", np.nan), errors="coerce")
    # decade screen state (queue.py era_status, read-only)
    era = cov.lccn + ":" + cov.decade.astype(str)
    cov["decade_screen_state"] = era.map(eras).where(cov.in_scope, "out_of_scope").fillna("pending")
    cov.loc[era.isin(stuck) & cov.in_scope, "decade_screen_state"] = "deprioritised"
    cov.loc[cov.source == "portal", "decade_screen_state"] = "no screen (portal source)"
    cov.loc[cov.source == ORD_SOURCE, "decade_screen_state"] = "no screen (ord_quiz source: OCR keyword locate)"
    # reads
    log("coverage: reads ...")
    first_done = {k for k in done if not k.endswith("_R")}
    rr_done = {k[:-2] for k in done if k.endswith("_R") and not k[:-2].endswith("_R")}
    n_rr = collections.Counter(re.sub(r"(_R)+$", "", k) for k in done if k.endswith("_R"))   # second and third readings
    cov["read"] = cov.issue_id.isin(first_done)
    cov["n_readings"] = cov.read.astype(int) + cov.issue_id.map(n_rr).fillna(0).astype(int)
    replaced = set(sup.values())
    winner = {v: k for k, v in sup.items()}         # issue -> the rescue re-read that replaced it (<id>_R or <id>_R_R)
    cov["reading_used"] = np.where(cov.issue_id.isin(replaced), "rescue_reread",
                                   np.where(cov.read, "first", ""))
    cov["reread_kind"] = np.where(cov.issue_id.isin(replaced), "rescue (replaces first)",
                                  np.where(cov.issue_id.isin(rr_done), "check or rescue (first stands)", ""))
    used = np.where(cov.reading_used == "rescue_reread", cov.issue_id.map(winner), cov.issue_id)
    d0 = cov.issue_id.map(lambda t: done.get(t, ("", "", ""))[0])
    cov["date_read"] = d0.replace("", np.nan)
    cov["date_reread"] = cov.issue_id.map(lambda t: done.get(t + "_R", ("", "", ""))[0]).replace("", np.nan)
    cov["reader_model"] = [reader_model(*done[t][1:]) if t in done else "" for t in used]
    cov["reread_model"] = [reader_model(*done[t + "_R"][1:]) if t + "_R" in done else "" for t in cov.issue_id]
    f = [facts.get(t) for t in used]
    cov["schema"] = [x[0] if x else "" for x in f]
    cov["n_local_reports"] = [x[1] if x else 0 for x in f]
    cov["has_local_report"] = [bool(x and x[2]) for x in f]
    cov["n_quotes"] = [x[3] if x else 0 for x in f]
    cov["has_distant_report"] = [bool(x and x[4]) for x in f]
    cov["first_reading_n_quotes"] = [facts[t][3] if t in facts else 0 for t in cov.issue_id]
    pq = prices.groupby("issue_id").size()
    pr = prices[prices.usd.notna() & prices["product"].notna()].groupby("issue_id").size()
    cov["n_quotes_priced"] = cov.issue_id.map(pr).fillna(0).astype(int)
    cov["n_quotes_in_prices"] = cov.issue_id.map(pq).fillna(0).astype(int)
    for c in ("n_local_reports", "n_quotes"):
        cov.loc[~cov.read, c] = 0
    cov["n_pages"] = pd.to_numeric(cov.n_pages, errors="coerce").astype("Int64")
    cov["edition"] = pd.to_numeric(cov.edition, errors="coerce").astype("Int64")
    cov["dist_mi"] = pd.to_numeric(cov.dist_mi, errors="coerce")
    cols = ["issue_id", "lccn", "source", "date", "year", "decade", "edition", "state", "town", "n_pages", "batch",
            "in_scope",
            "market_city_paper", "noncommercial", "sample_layer", "sample_layer_label", "screen_sample", "month_rank",
            "decade_screen_state", "read", "n_readings", "reading_used", "reread_kind", "date_read", "date_reread",
            "reader_model", "reread_model", "schema", "has_local_report", "n_local_reports", "n_quotes",
            "n_quotes_priced", "n_quotes_in_prices", "first_reading_n_quotes", "has_distant_report", "dist_mi"]
    cov = cov.sort_values(["lccn", "date", "edition"])
    not_in_index = sorted(first_done - set(cov.issue_id))
    return cov[cols].reset_index(drop=True), {"index_rows_not_in_all_ca": extra, "read_not_in_index": not_in_index,
                                             **dups}


def build_papers(papers, cov, prices):
    cov = cov.assign(lk=cov.lccn.str.lower())
    prices = prices[["lccn"]].assign(lk=prices.lccn.str.lower())
    c = cov.groupby("lk").agg(first_year_held=("year", "min"), last_year_held=("year", "max"),
                                n_issues_held=("issue_id", "size"), n_pages_held=("n_pages", "sum"),
                                n_issues_in_scope=("in_scope", "sum"), n_issues_read=("read", "sum"),
                                n_issues_with_local=("has_local_report", "sum"))
    yrs = cov.groupby("lk").year.agg(lambda s: len(set(s))).rename("n_years_held")
    q = prices.groupby("lk").size().rename("n_quotes")
    p = papers[papers.lccn.isin(c.index)].set_index("lccn")
    p = p.join(c).join(yrs).join(q)
    p["n_quotes"] = p.n_quotes.fillna(0).astype(int)
    p["market_city_paper"] = cov.groupby("lk").market_city_paper.first()
    nc = pd.read_csv(ROOT / "data/markets/noncommercial_papers.csv", dtype=str).drop_duplicates("lccn")
    p["noncommercial_kind"] = nc.assign(lccn=nc.lccn.str.lower()).drop_duplicates("lccn").set_index("lccn").kind.reindex(p.index).fillna("")
    p["noncommercial"] = p.noncommercial_kind != ""
    p = p.join(rail_match(p.reset_index()))
    cols = ["title", "source", "town", "county", "state", "state_abbr", "lat", "lon", "coord_fixed", "coord_fix_source",
            "town_loc", "county_loc", "lat_loc", "lon_loc", "language", "noncommercial", "noncommercial_kind",
            "market_city_paper", "loc_first_issue", "loc_last_issue", "first_year_held", "last_year_held",
            "n_years_held", "n_issues_held", "n_pages_held", "n_issues_in_scope", "n_issues_read",
            "n_issues_with_local", "n_quotes", "rail_gnis_id", "rail_match_km", "rail_first_year_lower",
            "rail_first_year_upper", "rail_first_exact", "rail_second_year_lower", "rail_second_year_upper"]
    for k in cols:
        if k not in p:
            p[k] = np.nan
    return p[cols].reset_index()


# ------------------------------------------------------------------ validation

def validate(cov, prices, flat_counts, status, ver, panel_path=None):
    v = {"version": ver}
    first = cov[cov.read]
    lm = (status or {}).get("local_markets", {})
    v["status_json"] = {k: lm.get(k) for k in ("issues_done", "issues_with_local", "price_rows", "papers_seen",
                                                "papers_with_local")}
    v["status_json_generated"] = (status or {}).get("generated")
    v["this_build"] = {
        "issues_read_first": int(len(first)),
        "issues_with_local_first_reading": int((first.first_reading_n_quotes > 0).sum()),
        "local_rows_first_reading": int(first.first_reading_n_quotes.sum()),
        "issues_with_local_in_use": int(first.has_local_report.sum()),
        "quotes_in_prices_table": int(len(prices)),
        "quotes_with_product_and_price": int((prices.usd.notna() & prices["product"].notna()).sum()),
        "papers_read": int(first.lccn.nunique()),
        "papers_with_local": int(first[first.has_local_report].lccn.nunique()),
        "rows_by_reading_flattened": flat_counts}
    v["notes"] = ("status.json counts first readings (task ids without _R) at its own generation time: issues_done = "
                  "read issues, issues_with_local = issues whose first reading has a local report with rows, "
                  "price_rows = their local rows. The dataset uses each issue's reading in use (a rescue re-read "
                  "replaces an empty or failed first reading), so issues_with_local_in_use >= the first-reading count.")
    if panel_path and Path(panel_path).exists():
        o = pd.read_parquet(panel_path, columns=["issue", "lccn", "date", "report", "row", "product", "usd",
                                                 "analysis_default", "schema", "price_text"])
        ni = set(prices.issue_id)
        oi = set(o.issue)
        both = ni & oi
        n_new = prices[prices.issue_id.isin(both)].groupby("issue_id").size()
        n_old = o[o.issue.isin(both)].groupby("issue").size()
        diff = (n_new - n_old.reindex(n_new.index)).fillna(0)
        dropped = sorted(oi - ni)
        cu = cov.set_index("issue_id")
        why = collections.Counter()
        for i in dropped:
            if i not in cu.index:
                why["not in the CA index (YEARS)"] += 1
            elif cu.at[i, "reading_used"] == "rescue_reread":
                why["rescue re-read replaced the first reading and has no local rows"] += 1
            elif not cu.at[i, "read"]:
                why["no longer finished on queue-state"] += 1
            else:
                why["reading now has no local rows"] += 1
        v["vs_panel_2026_12_09"] = {
            "panel_rows": int(len(o)), "panel_issues": int(len(oi)),
            "panel_analysis_default": int((o.analysis_default == 1).sum()),
            "new_rows": int(len(prices)), "new_issues_with_rows": int(len(ni)),
            "new_analysis_default": int((prices.analysis_default == 1).sum()),
            "issues_in_both": len(both), "issues_only_new": len(ni - oi), "issues_only_panel": len(dropped),
            "rows_in_issues_only_new": int(prices.issue_id.isin(ni - oi).sum()),
            "rows_in_issues_only_panel": int(o.issue.isin(set(dropped)).sum()),
            "issues_in_both_same_row_count": int((diff == 0).sum()),
            "issues_in_both_more_rows_now": int((diff > 0).sum()),
            "issues_in_both_fewer_rows_now": int((diff < 0).sum()),
            "net_row_change_in_common_issues": int(diff.sum()),
            "why_panel_issues_dropped": dict(why),
            "dropped_issue_examples": dropped[:20]}
        # same quotes, same parse? (common issues, matched on issue/report/row)
        m = prices[prices.issue_id.isin(both)][["issue_id", "report", "row", "price_text", "usd", "product"]].merge(
            o[o.issue.isin(both)].rename(columns={"issue": "issue_id"})[["issue_id", "report", "row", "price_text",
                                                                          "usd", "product"]],
            on=["issue_id", "report", "row"], how="inner", suffixes=("", "_panel"))
        same_txt = m.price_text.fillna("") == m.price_text_panel.fillna("")
        same_usd = (m.usd.fillna(-1) - m.usd_panel.fillna(-1)).abs() < 1e-6
        v["vs_panel_2026_12_09"]["matched_rows"] = int(len(m))
        v["vs_panel_2026_12_09"]["matched_same_text"] = int(same_txt.sum())
        v["vs_panel_2026_12_09"]["matched_same_text_same_usd"] = int((same_txt & same_usd).sum())
        v["vs_panel_2026_12_09"]["matched_same_text_product_changed"] = int(
            (same_txt & (m["product"].fillna("") != m.product_panel.fillna(""))).sum())
    return v


def summary_state_decade(cov, prices):
    c = cov[cov.in_scope]
    a = c.groupby(["state", "decade"]).agg(issues_in_scope=("issue_id", "size"), issues_read=("read", "sum"),
                                           issues_with_local=("has_local_report", "sum"),
                                           papers_read=("lccn", lambda s: s[c.loc[s.index, "read"]].nunique()))
    q = prices.groupby(["paper_state", "decade"]).agg(
        quotes=("quote_id", "size"), quotes_priced=("usd", "count"),
        quotes_analysis_default=("analysis_default", "sum"))
    q.index.names = ["state", "decade"]
    s = a.join(q, how="outer").fillna(0).astype(int).reset_index()
    s["share_read"] = (s.issues_read / s.issues_in_scope.where(s.issues_in_scope > 0)).round(4)
    return s


# ------------------------------------------------------------------ output

def write_table(df, out, name, ver):
    df = df.copy()
    df.insert(0, "dataset_version", ver)
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype("string")
    df.to_parquet(out / f"{name}.parquet", index=False, compression="zstd")
    df.to_csv(out / f"{name}.csv.gz", index=False, compression={"method": "gzip", "compresslevel": 6},
              float_format="%.6g")
    return {"rows": int(len(df)), "columns": list(df.columns),
            "parquet_bytes": (out / f"{name}.parquet").stat().st_size,
            "csv_gz_bytes": (out / f"{name}.csv.gz").stat().st_size}


def upload(out, ver_date):
    from huggingface_hub import HfApi
    api = HfApi()
    for dest in (f"{HF_PREFIX}/v{ver_date}", f"{HF_PREFIX}/latest"):
        assert dest.startswith(HF_PREFIX + "/") and "census_manufactures" not in dest
        log("upload ->", dest)
        api.upload_folder(repo_id=HF_REPO, repo_type="dataset", folder_path=str(out), path_in_repo=dest,
                          allow_patterns=["*.parquet", "*.csv.gz", "*.csv", "*.json", "*.md"],
                          commit_message=f"market_local dataset {ver_date} ({dest})")


def extract(queue, work):
    """Child process: everything read from the queue folder -> work/rows_all.csv.gz and work/extract.pkl."""
    import pickle
    q = load_queue_module(queue)          # sets QUEUE_WORKTREE before commodities reads it
    import commodities as C
    log("done markers ...")
    done = read_done(queue, C)
    log(len(done), "done markers; issue facts ...")
    facts = issue_facts(queue, C)
    sup = C.superseding_rereads(Path(queue) / "results" / "market_local")
    log(len(facts), "results;", len(sup), "rescue re-reads replace a first reading")
    log("decade screen state (queue.era_status, read-only) ...")
    try:
        src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
        eras, stuck = q.era_status(src), set(q._STUCK)
    except Exception as e:      # never fail the dataset on the queue's bookkeeping
        log("era_status failed:", e)
        eras, stuck = {}, set()
    ord_rows, ord_facts = ord_issue_rows(C)
    log(len(ord_rows), "Ord Quiz rows in", len(ord_facts), "issues (source ord_quiz)")
    facts.update(ord_facts)
    for tid in ord_facts:
        done[tid] = ("", *ORD_READER)
    log("flatten: iter_rows + standardize (main's parser) ...")
    counts = flatten(queue, Path(work) / "rows_all.csv.gz", C, ord_rows)
    log("flattened", counts)
    with open(Path(work) / "extract.pkl", "wb") as f:
        pickle.dump({"done": done, "facts": facts, "sup": sup, "eras": eras, "stuck": stuck, "counts": counts}, f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queue", required=True, help="queue-state folder (sparse or full checkout)")
    ap.add_argument("--out", default=str(ROOT / "output" / "dataset" / "build"))
    ap.add_argument("--work", help="scratch folder (default: OUT/_work, removed at the end)")
    ap.add_argument("--compare-panel", help="rows.parquet of the 2026-12-09 analysis panel (claude/analysis-panel)")
    ap.add_argument("--upload", action="store_true", help="upload OUT to the Hugging Face dataset")
    ap.add_argument("--date", help="version date (default: today UTC)")
    ap.add_argument("--stage", choices=["extract"], help=argparse.SUPPRESS)
    ap.add_argument("--keep-work", action="store_true", help="keep (and reuse) the scratch folder's queue extract")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(a.work) if a.work else out / "_work"
    work.mkdir(parents=True, exist_ok=True)
    if a.stage == "extract":
        extract(a.queue, work)
        return
    day = a.date or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    main_sha = git("rev-parse", "HEAD")
    qs_sha = git("rev-parse", "HEAD", cwd=a.queue)
    ver = f"{day}+main.{main_sha[:10]}+queue.{qs_sha[:10]}"
    log("version", ver)
    # the queue reads run in a child process: its archive cache and the queue module's memory are freed afterwards
    if not (a.keep_work and (work / "extract.pkl").exists()):
        subprocess.run([sys.executable, __file__, "--stage", "extract", "--queue", str(a.queue), "--work", str(work),
                        "--out", str(out)], check=True)
    import pickle
    with open(work / "extract.pkl", "rb") as f:
        x = pickle.load(f)
    done, facts, sup, eras, stuck, flat_counts = (x[k] for k in ("done", "facts", "sup", "eras", "stuck", "counts"))
    os.environ["QUEUE_WORKTREE"] = str(a.queue)
    import commodities as C
    papers = load_papers(a.queue)
    p = build_prices(work / "rows_all.csv.gz", C, papers, done)
    prices = finish_prices(p)
    del p
    cov, cov_notes = build_coverage(a.queue, eras, stuck, done, facts, sup, prices, papers)
    pap = build_papers(papers, cov, prices)
    try:
        status = json.loads((Path(a.queue) / "status.json").read_text(encoding="utf-8"))
    except Exception:
        status = None
    val = validate(cov, prices, flat_counts, status, ver, a.compare_panel)
    val["coverage_notes"] = {"index_rows_not_in_all_ca": cov_notes["index_rows_not_in_all_ca"],
                             "all_ca_duplicate_issue_rows": cov_notes["all_ca_duplicate_issue_rows"],
                             "market_index_duplicate_issue_rows": cov_notes["market_index_duplicate_issue_rows"],
                             "portal_index_duplicate_issue_rows": cov_notes.get("portal_index_duplicate_issue_rows"),
                             "read_issues_not_in_index": len(cov_notes["read_not_in_index"]),
                             "read_issues_not_in_index_examples": cov_notes["read_not_in_index"][:20]}
    val["flags"] = {c: int(prices[c].sum()) for c in prices.columns if c.startswith("flag_")}
    val["place_tier"] = prices.place_tier.fillna("").value_counts().to_dict()
    val["price_side"] = prices.price_side.fillna("").value_counts().to_dict()
    val["reader_model_quotes"] = prices.reader_model.value_counts().to_dict()
    val["reader_model_issues"] = cov[cov.read].reader_model.value_counts().to_dict()
    val["decade_screen_state_issues"] = cov[cov.in_scope].decade_screen_state.value_counts().to_dict()
    sd = summary_state_decade(cov, prices)
    sd.to_csv(out / "summary_state_decade.csv", index=False)
    info = {"version": ver, "date": day, "main_sha": main_sha, "queue_state_sha": qs_sha,
            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "tables": {}}
    log("writing tables ...")
    info["tables"]["prices"] = write_table(prices, out, "prices", ver)
    info["tables"]["coverage"] = write_table(cov, out, "coverage", ver)
    info["tables"]["papers"] = write_table(pap, out, "papers", ver)
    (out / "validation.json").write_text(json.dumps(val, indent=1, default=str))
    (out / "dataset_info.json").write_text(json.dumps(info, indent=1, default=str))
    card = (ROOT / "docs" / "DATASET.md").read_text(encoding="utf-8") if (ROOT / "docs" / "DATASET.md").exists() else ""
    tb = "\n".join(f"| `{k}` | {t['rows']:,} | {t['parquet_bytes'] / 1e6:.1f} MB | {t['csv_gz_bytes'] / 1e6:.1f} MB |"
                   for k, t in info["tables"].items())
    (out / "README.md").write_text(
        f"# market_local dataset, version {ver}\n\nBuilt {info['built_at']} from main `{main_sha[:10]}` and "
        f"queue-state `{qs_sha[:10]}` by `scripts/dataset/build.py`.\n\n| table | rows | parquet | csv.gz |\n"
        f"|---|---|---|---|\n{tb}\n\n`validation.json`: counts against status.json and the 2026-12-09 analysis panel; "
        f"`summary_state_decade.csv`: issues read and quotes by state and decade.\n\n---\n\n{card}", encoding="utf-8")
    if not a.keep_work:
        shutil.rmtree(work, ignore_errors=True)
    log(json.dumps(val.get("this_build"), default=str))
    if a.upload:
        upload(out, day)
    log("done", out)


if __name__ == "__main__":
    main()
