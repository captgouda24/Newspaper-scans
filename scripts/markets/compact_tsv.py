"""Compact tab-separated reader output for market_local, and its converter to market_local/v1 (issue.json).

Claude readers (scripts/lanes.py claude lanes) write WORKDIR/issue.tsv instead of issue.json: about 35% fewer output
tokens, same rows (output/cost_tests/reader_variants.md, #8). `feeder.py finish` converts it with to_json() and then
validates issue.json as before. Non-Claude readers (solo mode, Codex lanes) keep writing issue.json.

  python3 -I scripts/markets/compact_tsv.py WORKDIR     (converts WORKDIR/issue.tsv into WORKDIR/out/issue.json)
"""
import json, os, sys

TSV_NAME = "issue.tsv"     # in the issue's work dir, next to out/ (out/ is what goes to the queue: JSON only)

SPEC = """OUTPUT: write issue.tsv (path below), plain text, one record per line, fields separated by a TAB, an empty \
field = not printed. Lines:
P<TAB><page_seq of every image, space separated>
R<TAB>page_seq<TAB>x0 y0 x1 y1<TAB>L or D (local / distant)<TAB>heading<TAB>market_place<TAB>date_text<TAB>source_text<TAB>note
then, under each local R line, one line per price row (none for a distant report):
<TAB>section<TAB>commodity_text<TAB>grade_text<TAB>price_text<TAB>per_text<TAB>side b/s/u (buying/selling/unspecified)<TAB>legible 1/0
N<TAB>notes (anything odd; omit the line if none)
Example:
P\t3 6
R\t3\t0.06 0.70 0.18 0.84\tL\tOSKALOOSA MARKETS.\tOskaloosa\tCorrected Wednesday\t\t
\t\tWheat\tNo. 2\t60@65\tper bu\tb\t1
R\t6\t0.5 0.1 0.7 0.3\tD\tCHICAGO GRAIN\tChicago\t\t\t
An issue with no market report: only the P line (and N if useful)."""

SIDE = {"b": "buying", "s": "selling", "u": "unspecified"}


def _nul(s):
    return (s.strip() or None) if s is not None else None


def parse(text, tid, screen=None):
    """issue.tsv text -> market_local/v1 dict. Raises ValueError("line N: ...") on lines it cannot read."""
    out = {"schema": "market_local/v1", "issue": tid, "pages_checked": [], "reports": [], "screen": screen,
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
                bbox = [float(x) for x in f[2].replace(",", " ").replace("[", " ").replace("]", " ").split()]
                out["reports"].append({"page_seq": int(f[1]), "bbox": bbox,
                                       "distant": f[3].strip().upper().startswith("D"), "heading": _nul(f[4]),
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
