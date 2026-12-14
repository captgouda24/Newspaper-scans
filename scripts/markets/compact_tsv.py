"""Compact tab-separated reader output for market_local, and its converter to market_local/v2 (issue.json).

Claude readers (scripts/lanes.py claude lanes) write WORKDIR/issue.tsv instead of issue.json: about 35% fewer output
tokens, same rows (output/cost_tests/reader_variants.md, #8). `feeder.py finish` converts it with to_json() and then
validates issue.json as before (after repair(): a bbox written as four fields, swapped corners or
percentages are fixed without asking the reader). Non-Claude readers (solo mode, Codex lanes) keep writing issue.json.

  python3 -I scripts/markets/compact_tsv.py WORKDIR     (converts WORKDIR/issue.tsv into WORKDIR/out/issue.json)
"""
import json, os, re, sys

TSV_NAME = "issue.tsv"     # in the issue's work dir, next to out/ (out/ is what goes to the queue: JSON only)

SCHEMA = "market_local/v2"   # v2 (2026-12-09, notes/all_markets.md): every market report is transcribed with its
# market_place; only wire reports of the big exchanges are noted without rows ("distant": true = such a wire report).
# v1: only local reports were transcribed ("distant": true = any non-local report).
# 2026-12-14 (same schema, notes/securities_stubs.md): a stock, bond or money table is noted as a stub, kind S here,
# "report_type": "securities" with no rows in issue.json (the key is absent on every other report). Commodity rows are
# unchanged, so readings before and after stay comparable.
SECURITIES = "securities"
# report_type values read as a securities stub (exact; never a prefix: "stock" would catch "stock_yards")
SECURITIES_WORDS = {"securities", "security", "stocks", "bonds", "stocks and bonds", "stocks_bonds", "money",
                    "money_gold_exchange", "gold", "exchange"}

SPEC = """OUTPUT: write issue.tsv (path below), plain text, one record per line, fields separated by a TAB, an empty \
field = not printed. Lines:
P<TAB><page_seq of every image, space separated>
R<TAB>page_seq<TAB>x0 y0 x1 y1<TAB>M, W or S (market report transcribed / wire report noted only / stock, bond or money table noted only)<TAB>heading<TAB>market_place<TAB>date_text<TAB>source_text<TAB>note
(the bbox is ONE field: its four numbers separated by spaces)
then, under each M line, one line per price row (none under a W or S line):
<TAB>section<TAB>commodity_text<TAB>grade_text<TAB>price_text<TAB>per_text<TAB>side b/s/u (buying/selling/unspecified)<TAB>legible 1/0
(a line printed with no price, its price space blank or "a", is left out; an illegible price is written "?")
N<TAB>notes (anything odd; omit the line if none)
Example:
P\t3 6
R\t3\t0.06 0.70 0.18 0.84\tM\tOSKALOOSA MARKETS.\tOskaloosa\tCorrected Wednesday\t\t
\t\tWheat\tNo. 2\t60@65\tper bu\tb\t1
R\t3\t0.20 0.70 0.31 0.84\tM\tMARKETS.\tSt. Joseph\t\t\t
\t\tWheat\t\t55@60\t\tu\t1
R\t6\t0.5 0.1 0.7 0.3\tW\tCHICAGO GRAIN\tChicago\t\t\t
R\t6\t0.72 0.1 0.98 0.4\tS\tSTOCKS AND BONDS\tNew York\t\t\t
An issue with no market report: only the P line (and N if useful)."""

SIDE = {"b": "buying", "s": "selling", "u": "unspecified"}


def _nul(s):
    return (s.strip() or None) if s is not None else None


_NUM = re.compile(r"^\s*[\[(]?\s*-?\d*\.?\d+\s*[\])]?\s*,?\s*$")


def _nums(s):
    return [float(x) for x in re.findall(r"-?\d*\.?\d+", s or "")]


def repair_bbox(b):
    """A reader's bbox, as written, -> [x0, y0, x1, y1] page fractions where a deterministic fix is safe; else returned
    as is (the validator then asks the reader). Fixes: numbers given as strings, percentages (all values 1-100: /100),
    a value a hair outside 0-1 (clamped, up to 0.02), swapped corners (x0 > x1 or y0 > y1)."""
    try:
        v = [float(x) for x in (b if isinstance(b, (list, tuple)) else _nums(str(b)))]
    except (TypeError, ValueError):
        return b
    if len(v) != 4:
        return b
    if all(0 <= x <= 100 for x in v) and max(v) > 1.02:
        v = [x / 100 for x in v]
    if any(x < -0.02 or x > 1.02 for x in v):
        return v
    v = [min(1.0, max(0.0, x)) for x in v]
    x0, y0, x1, y1 = v
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def repair(d, zooms=None):
    """Deterministic fixes of a parsed or JSON reading before validation (feeder.py finish): a securities stub's kind
    normalized and its distant flag cleared, each report's bbox
    (repair_bbox), rows printed without a price dropped (PRICELESS), then, given the images shown (zooms.json),
    each report's page (repair_pages). Returns the number of reports changed."""
    n = 0
    for r in d.get("reports") or []:
        if isinstance(r, dict) and str(r.get("report_type") or "").strip().lower() in SECURITIES_WORDS:
            # a securities stub (rule 5a): its kind spelled one way and never also marked distant. Rows are NOT
            # dropped here: a stub with rows may be a commodity table marked S by mistake, so validation sends it back
            if r.get("report_type") != SECURITIES or r.get("distant"):
                r.update(report_type=SECURITIES, distant=False)
                n += 1
        elif isinstance(r, dict) and "report_type" in r:
            r.pop("report_type")        # the key marks securities stubs only (another kind or null: left out)
            n += 1
        rows = r.get("rows") or []
        keep = [w for w in rows if not _priceless(w)]
        if len(keep) != len(rows):
            r["rows"] = keep
            n += 1
        if "bbox" in r:
            b = repair_bbox(r["bbox"])
            if b != r["bbox"]:
                r["bbox"] = b
                n += 1
    return n + repair_pages(d, zooms)


PRICE_MARK = re.compile(r"[0-9?½¼¾⅓⅔⅛⅜⅝⅞]")


def _priceless(w):
    """a row with a commodity and no price: a line the paper prints with its price space blank or "a" """
    return (isinstance(w, dict) and bool((w.get("commodity_text") or "").strip())
            and not PRICE_MARK.search(str(w.get("price_text") or "")))


def _row_ok(g):
    return bool(g[2].strip() and re.search(r"[0-9?]", g[4]) and g[6].strip().lower()[:1] in ("b", "s", "u")
                and len(g[6].strip()) <= 11 and g[7].strip().lower() in ("", "0", "1", "true", "false"))


def fix_row(f):
    """A price row's fields re-aligned when a TAB is missing or extra (openweight_test.local_tsv_fix, as tested on
    every model): the first reading that gives a commodity, a price with a digit and b/s/u + 0/1 at the end: as
    written; with one empty field dropped; with an empty field added after the leading TAB; read from the right.
    The row as written if no reading works (the check then reports it)."""
    cands = [f]
    if len(f) > 8:
        cands += [f[:k] + f[k + 1:] for k in range(1, len(f) - 2) if not f[k].strip()]
    if len(f) < 8:
        cands.append(f[:1] + [""] + f[1:])
    if len(f) >= 7:
        cands.append(["", " ".join(x.strip() for x in f[1:-6] if x.strip())] + f[-6:])
    for c in cands:
        g = (c + [""] * 8)[:8] if len(c) <= 8 else c[:7] + ["\t".join(c[7:])]
        if _row_ok(g):
            return g
    return f


def _holds(z, c, tol=0.02):
    b = z["box"]
    return b[0] - tol <= c[0] <= b[2] + tol and b[1] - tol <= c[1] <= b[3] + tol


def repair_pages(d, zooms):
    """page_seq of each report checked against the images the reader was shown (zooms.json): Sonnet often writes the
    IMAGE number as the page ("R 1" for image 1, a zoom of page 3; effort_routing.md: 17-46% of reports at medium).
    A report whose box centre lies in no zoom of its page moves to image k's page when it is "image k" and that zoom
    holds it, else to the one page whose zooms hold it. pages_checked becomes the pages shown if it names others.
    Returns the number of reports moved."""
    if not zooms:
        return 0
    shown = sorted({z["page_seq"] for z in zooms})
    n = 0
    for r in d.get("reports") or []:
        b, pg = r.get("bbox"), r.get("page_seq")
        if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)):
            if pg not in shown and isinstance(pg, int) and 1 <= pg <= len(zooms):
                r["page_seq"] = zooms[pg - 1]["page_seq"]
                n += 1
            continue
        c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        if pg in shown and any(z["page_seq"] == pg and _holds(z, c) for z in zooms):
            continue
        new = None
        if isinstance(pg, int) and 1 <= pg <= len(zooms) and _holds(zooms[pg - 1], c):
            new = zooms[pg - 1]["page_seq"]
        else:
            ps = {z["page_seq"] for z in zooms if z.get("kind") != "overview" and _holds(z, c)}
            if len(ps) == 1:
                new = ps.pop()
            elif pg not in shown and isinstance(pg, int) and 1 <= pg <= len(zooms):
                new = zooms[pg - 1]["page_seq"]
        if new is not None and new != pg:
            r["page_seq"] = new
            n += 1
    if any(p not in shown for p in d.get("pages_checked") or []):
        d["pages_checked"] = shown
    return n


def _flag_distant(s):
    """W (wire report, noted only) -> True. D (v1 'distant') is read the same way; M, L, S or empty -> False."""
    return (s or "").strip().upper()[:1] in ("W", "D")


def _flag_securities(s):
    """S (a stock, bond or money table, noted only) -> True"""
    return (s or "").strip().upper()[:1] == "S"


def is_securities(r):
    """a securities stub (rule 5a of work/types/market_local.md): never a market report, never in a price panel"""
    return isinstance(r, dict) and r.get("report_type") == SECURITIES


def noted_only(r):
    """a report noted without rows by rule: a wire report of a big exchange ("distant") or a securities stub"""
    return isinstance(r, dict) and bool(r.get("distant") or r.get("report_type") == SECURITIES)


def kind_letter(r):
    """M, W or S for a parsed report (the inverse of the R line's kind field)"""
    return "S" if is_securities(r) else "W" if r.get("distant") else "M"


def parse(text, tid, screen=None):
    """issue.tsv text -> market_local/v2 dict. Raises ValueError("line N: ...") on lines it cannot read.
    A bbox written as four TAB-separated fields (seen from Sonnet) is joined back into one; repair() fixes the rest."""
    out = {"schema": SCHEMA, "issue": tid, "pages_checked": [], "reports": [], "screen": screen,
           "notes": None}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.rstrip("\r")
        if not line.strip():
            continue
        f = line.split("\t")
        k = f[0].strip().upper()
        try:
            if k == "P":
                out["pages_checked"] = [int(x) for x in " ".join(f[1:]).replace(",", " ").split()]
            elif k == "N":
                out["notes"] = _nul("\t".join(f[1:]))
            elif k == "R":
                f += [""] * (9 - len(f))
                if len(_nums(f[2])) == 1 and all(_NUM.match(x) for x in f[3:6]):     # bbox in 4 fields: join them
                    f = f[:2] + [" ".join(f[2:6])] + f[6:]
                    f += [""] * (9 - len(f))
                bbox = repair_bbox([float(x) for x in f[2].replace(",", " ").replace("[", " ").replace("]", " ").split()])
                rep = {"page_seq": int(f[1]), "bbox": bbox, "distant": _flag_distant(f[3])}
                if _flag_securities(f[3]):
                    rep["report_type"] = SECURITIES
                rep.update({"heading": _nul(f[4]), "market_place": _nul(f[5]), "date_text": _nul(f[6]),
                            "source_text": _nul(f[7]), "note": _nul("\t".join(f[8:])), "rows": []})
                out["reports"].append(rep)
            elif f[0] == "":
                if not out["reports"]:
                    raise ValueError("a price row before any R line")
                f = fix_row(f)
                f += [""] * (8 - len(f))
                if f[2].strip() and not PRICE_MARK.search(f[4]):
                    continue        # a line the paper prints without a price ("White Beans ... a ... bushel")
                out["reports"][-1]["rows"].append({
                    "section": _nul(f[1]), "commodity_text": _nul(f[2]), "grade_text": _nul(f[3]),
                    "price_text": _nul(f[4]), "per_text": _nul(f[5]),
                    "side": SIDE.get(f[6].strip().lower()[:1], "unspecified"),
                    "legible": f[7].strip().lower() not in ("0", "false", "f", "n", "no")})
            else:
                raise ValueError(f"starts with {f[0][:20]!r}; lines start with P, R, N or a TAB")
        except ValueError as e:
            raise ValueError(f"{TSV_NAME} line {n}: {e}") from None
    return out


def to_json(W):
    """Convert W/issue.tsv into W/out/issue.json, keeping `schema`, `issue` and `screen` of the existing issue.json.
    Returns the dict. Raises ValueError with a line number if the TSV cannot be read."""
    j = os.path.join(W, "out", "issue.json")
    try:
        old = json.load(open(j, encoding="utf-8"))
    except Exception:
        old = {}
    tid = old.get("issue") or os.path.basename(os.path.normpath(W))
    out = parse(open(os.path.join(W, TSV_NAME), encoding="utf-8").read(), tid, old.get("screen"))
    os.makedirs(os.path.dirname(j), exist_ok=True)
    tmp = j + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, j)
    return out


def no_reading(W):
    """True when W/out/issue.json is still the placeholder pre-locate wrote (no reports, no pages checked, no notes) and
    no issue.tsv is waiting: nobody read the issue (e.g. every model call failed). `feeder.py finish` then releases
    the issue instead of submitting it as read and empty (2026-12-09: 154 issues were lost that way in bursts of
    failing calls)."""
    if pending(W):
        return False
    try:
        d = json.load(open(os.path.join(W, "out", "issue.json"), encoding="utf-8"))
    except Exception:
        return False        # unreadable: validation reports it
    return not d.get("reports") and not d.get("pages_checked") and d.get("notes") in (None, "")


def pending(W):
    """True when W/issue.tsv exists and is newer than out/issue.json (i.e. it holds the reader's latest answer)."""
    t, j = os.path.join(W, TSV_NAME), os.path.join(W, "out", "issue.json")
    return os.path.exists(t) and (not os.path.exists(j) or os.path.getmtime(t) >= os.path.getmtime(j))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    r = to_json(sys.argv[1])
    print(f"converted: {len(r['reports'])} reports, {sum(len(x['rows']) for x in r['reports'])} rows")
