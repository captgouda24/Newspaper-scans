"""Give every portal title a gazetteer town, after reading_stage.py queue-files (run by portal_queue.sh).

queue-files takes a paper's town from the scrape when it has one, as it is: UNL's student papers come with
"Lincoln (UNL campus)", which is no Nebraska place, so the title got no county or coordinates (2026-12-12: The daily
Nebraskan, The Nebraskan, Hesperian student). For each title without coordinates this retries the gazetteer with a
trailing "(...)" removed and, when that finds the town, sets it in reading_titles.csv (city, county, lat, lon) and in
the queue's portal_titles.json (city, the PAPER line's place). The gazetteer is the title's own state's (Texas and
Oklahoma titles of the UNT portals and Advantage titles outside Nebraska: reading_stage.unt_place, which already drops
the "(...)" and falls back to the county). PORTAL_TITLES_JSON may name several files, comma-separated
(portal_titles.json,portal_unt_titles.json,portal_adv_titles.json); a missing one is skipped. Uses main's reading_stage.py read-only (gazetteer, gkey, unt_place).
Prints the titles still without coordinates (one JSON list).

With INDEX (the queue's index_markets_portal.tsv.gz) it also moves every row of a UNL student paper (STUDENT_LCCNS)
to the end of the index, after all other portal rows, keeping both groups' order: the portal source is read in index
order, and the student papers are low value (Lincoln already has CA market papers; plan 2026-12-12: "screened last"),
yet the oldest (Hesperian student, 1876) came first. A title with a "(... campus)" scrape town that is not in the set
is reported (::warning::) so it can be added.

  python3 -I .github/scripts/portal_titles_fix.py TITLES_CSV PORTAL_TITLES_JSON[,MORE_JSON] [INDEX]
"""
import csv, gzip, importlib.util, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("reading_stage", ROOT / "scripts" / "portal" / "reading_stage.py")
RS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RS)

# UNL student papers, Lincoln (scrape town "Lincoln (UNL campus)"): Hesperian student, The Nebraskan, The daily Nebraskan
STUDENT_LCCNS = frozenset({"unlsn96080316", "unlsn96080313", "unlsn96080312"})


def students_last(index_path):
    """Move the student papers' rows to the end of the index (stable). Rewrites the file only when the order changes
    (gzip mtime 0); returns the number of student rows."""
    with gzip.open(index_path, "rt", encoding="utf-8") as fh:
        lines = fh.read().splitlines(keepends=True)
    hdr, rows = lines[0], [r for r in lines[1:] if r.strip()]
    col = hdr.rstrip("\n").split("\t").index("lccn")
    stud = [r for r in rows if r.split("\t")[col] in STUDENT_LCCNS]
    new = [r for r in rows if r.split("\t")[col] not in STUDENT_LCCNS] + stud
    if new != rows:
        with open(index_path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
            gz.write((hdr + "".join(new)).encode("utf-8"))
    print(f"portal index: {len(stud)} student-paper row(s) of {len(rows)} last"
          f"{' (reordered)' if new != rows else ''}", file=sys.stderr)
    return len(stud)


def main(csv_path, json_path, index_path=None):
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))
    for r in rows:
        if re.search(r"\(.*campus.*\)", r["city"], re.I) and r["lccn"] not in STUDENT_LCCNS:
            print(f"::warning::{r['lccn']} {r['title']!r} ({r['city']}): campus paper not in STUDENT_LCCNS "
                  "(.github/scripts/portal_titles_fix.py), so not moved to the end of the portal index", file=sys.stderr)
    jsons = {p: json.loads(Path(p).read_text(encoding="utf-8")) for p in json_path.split(",") if Path(p).exists()}
    fixed, left, touched = [], [], set()
    for r in rows:
        if r["lat"]:
            continue
        town = re.sub(r"\s*\(.*\)\s*$", "", r["city"]).strip()
        if r.get("site") in RS.UNT_SITES or (r.get("site") == "adv" and r.get("state") not in ("", "Nebraska")):
            g = RS.unt_place(town, r.get("county", ""), r.get("state", ""))[1]     # county mean as the fall-back
        else:
            c = RS.gazetteer(RS.STATE_ABBR.get(r.get("state") or "Nebraska", "NE")).get(RS.gkey(town), []) if town else []
            g = c[0] if c else {}
        if not g:
            left.append(f"{r['lccn']} {r['city']}")
            continue
        r.update(city=g["name"].lower(), county=(g.get("county") or "").lower(), lat=g.get("lat", ""),
                 lon=g.get("lon", ""))
        for p, titles in jsons.items():
            if r["lccn"] in titles:
                titles[r["lccn"]]["city"] = g["name"]
                touched.add(p)
        fixed.append(f"{r['lccn']} -> {g['name']}, {g.get('county')}")
    if fixed:
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, RS.TITLE_COLS)
            w.writeheader()
            w.writerows(rows)
        for p in touched:
            Path(p).write_text(json.dumps(jsons[p], ensure_ascii=False, indent=0))
    for f in fixed:
        print("town fixed:", f, file=sys.stderr)
    if index_path:
        students_last(index_path)
    print(json.dumps(left, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:4])
