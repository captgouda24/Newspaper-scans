"""Check a market_local result: python3 -I scripts/markets/validate_local.py PARAMS.json WORKDIR/out
Prints problems (exit 1) or OK with counts."""
import json, os, sys
P = json.load(open(sys.argv[1])); f = os.path.join(sys.argv[2], "issue.json")
errs = []
try:
    R = json.load(open(f))
except Exception as e:
    sys.exit(f"cannot read {f}: {e}")
seqs = {p["page_seq"] for p in P["pages"]}
if R.get("issue") != P["task_id"]:
    errs.append(f"issue should be {P['task_id']}")
if not isinstance(R.get("reports"), list):
    errs.append("reports must be a list")
nloc = nrows = nsec = 0
for i, r in enumerate(R.get("reports") or []):
    w = f"report {i + 1}"
    if r.get("page_seq") not in seqs:
        errs.append(f"{w}: page_seq {r.get('page_seq')} is not a page of this issue")
    b = r.get("bbox")
    if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in b) and b[0] < b[2] and b[1] < b[3]):
        errs.append(f"{w}: bbox must be [x0,y0,x1,y1] page fractions")
    if not isinstance(r.get("distant"), bool):
        errs.append(f"{w}: distant must be true or false")
    if "report_type" in r and r["report_type"] != "securities":
        errs.append(f"{w}: report_type is only for a securities table (\"securities\"); leave it out otherwise")
    if r.get("report_type") == "securities":
        nsec += 1
        if r.get("rows"):
            errs.append(f"{w}: a securities table (stocks, bonds, money) is noted only: heading, place and box, no "
                        f"rows. If it holds farm produce or other commodity prices, it is a market report: drop "
                        f"report_type (TSV: kind M) and keep the rows")
        if r.get("distant"):
            errs.append(f"{w}: a securities table has \"distant\": false (report_type marks it)")
        continue
    if r.get("distant"):
        if r.get("rows"):
            errs.append(f"{w}: distant (wire) reports get heading, place and box only (rows must be empty)")
        continue
    nloc += 1
    rows = r.get("rows") or []
    if not rows:
        errs.append(f"{w}: a transcribed report needs at least one price row")
    for j, x in enumerate(rows):
        if not x.get("commodity_text") or not x.get("price_text"):
            errs.append(f"{w} row {j + 1}: commodity_text and price_text are required")
        if x.get("side") not in ("buying", "selling", "unspecified"):
            errs.append(f"{w} row {j + 1}: side must be buying, selling or unspecified")
    nrows += len(rows)
if errs:
    print("\n".join(errs)); sys.exit(1)
# market_local/v2: "distant" = a wire report of a big exchange, noted without rows; "report_type": "securities" = a
# stock, bond or money table, noted without rows (2026-12-14); every other report is transcribed
print(f"OK: {nloc} market reports, {nrows} price rows, {len(R.get('reports') or []) - nloc - nsec} wire reports noted, "
      f"{nsec} securities tables noted")
