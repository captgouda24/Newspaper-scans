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

SPEC = """OUTPUT: write issue.tsv (path below), plain text, one record per line, fields separated by a TAB, an empty \
field = not printed. Lines:
P<TAB><page_seq of every image, space separated>
R<TAB>page_seq<TAB>x0 y0 x1 y1<TAB>M or W (market report transcribed / wire report noted only)<TAB>heading<TAB>market_place<TAB>date_text<TAB>source_text<TAB>note
(the bbox is ONE field: its four numbers separated by spaces)
then, under each M line, one line per price row (none under a W line):
<TAB>section<TAB>commodity_text<TAB>grade_text<TAB>price_text<TAB>per_text<TAB>side b/s/u (buying/selling/unspecified)<TAB>legible 1/0
N<TAB>notes (anything odd; omit the line if none)
Example:
P\t3 6
R\t3\t0.06 0.70 0.18 0.84\tM\tOSKALOOSA MARKETS.\tOskaloosa\tCorrected Wednesday\t\t
\t\tWheat\tNo. 2\t60@65\tper bu\tb\t1
R\t3\t0.20 0.70 0.31 0.84\tM\tMARKETS.\tSt. Joseph\t\t\t
\t\tWheat\t\t55@60\t\tu\t1
R\t6\t0.5 0.1 0.7 0.3\tW\tCHICAGO GRAIN\tChicago\t\t\t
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


def repair(d):
    """Deterministic fixes of a parsed or JSON reading before validation (feeder.py finish): each report's bbox
    (repair_bbox). Returns the number of reports changed."""
    n = 0
    for r in d.get("reports") or []:
        if "bbox" in r:
            b = repair_bbox(r["bbox"])
            if b != r["bbox"]:
                r["bbox"] = b
                n += 1
    return n


def _flag_distant(s):
    """W (wire report, noted only) -> True. D (v1 'distant') is read the same way; M, L or empty -> False."""
    return (s or "").strip().upper()[:1] in ("W", "D")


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
                out["reports"].append({"page_seq": int(f[1]), "bbox": bbox,
                                       "distant": _flag_distant(f[3]), "heading": _nul(f[4]),
                                       "market_place": _nul(f[5]), "date_text": _nul(f[6]),
                                       "source_text": _nul(f[7]), "note": _nul("\t".join(f[8:])), "rows": []})
            elif f[0] == "":
                if not out["reports"]:
                    raise ValueError("a price row before any R line")
                f += [""] * (8 - len(f))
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


def pending(W):
    """True when W/issue.tsv exists and is newer than out/issue.json (i.e. it holds the reader's latest answer)."""
    t, j = os.path.join(W, TSV_NAME), os.path.join(W, "out", "issue.json")
    return os.path.exists(t) and (not os.path.exists(j) or os.path.getmtime(t) >= os.path.getmtime(j))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    r = to_json(sys.argv[1])
    print(f"converted: {len(r['reports'])} reports, {sum(len(x['rows']) for x in r['reports'])} rows")
