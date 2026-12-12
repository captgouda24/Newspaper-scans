"""Give every portal title a gazetteer town, after reading_stage.py queue-files (run by portal_queue.sh).

queue-files takes a paper's town from the scrape when it has one, as it is: UNL's student papers come with
"Lincoln (UNL campus)", which is no Nebraska place, so the title got no county or coordinates (2026-12-12: The daily
Nebraskan, The Nebraskan, Hesperian student). For each title without coordinates this retries the gazetteer with a
trailing "(...)" removed and, when that finds the town, sets it in reading_titles.csv (city, county, lat, lon) and in
the queue's portal_titles.json (city, the PAPER line's place). Uses main's reading_stage.py read-only (gazetteer, gkey).
Prints the titles still without coordinates (one JSON list).

  python3 -I .github/scripts/portal_titles_fix.py TITLES_CSV PORTAL_TITLES_JSON
"""
import csv, importlib.util, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("reading_stage", ROOT / "scripts" / "portal" / "reading_stage.py")
RS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RS)


def main(csv_path, json_path):
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))
    titles = json.loads(Path(json_path).read_text(encoding="utf-8"))
    gz, fixed, left = RS.gazetteer(), [], []
    for r in rows:
        if r["lat"]:
            continue
        town = re.sub(r"\s*\(.*\)\s*$", "", r["city"]).strip()
        c = gz.get(RS.gkey(town), []) if town else []
        if not c:
            left.append(f"{r['lccn']} {r['city']}")
            continue
        g = c[0]
        r.update(city=g["name"].lower(), county=(g.get("county") or "").lower(), lat=g.get("lat", ""),
                 lon=g.get("lon", ""))
        if r["lccn"] in titles:
            titles[r["lccn"]]["city"] = g["name"]
        fixed.append(f"{r['lccn']} -> {g['name']}, {g.get('county')}")
    if fixed:
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, RS.TITLE_COLS)
            w.writeheader()
            w.writerows(rows)
        Path(json_path).write_text(json.dumps(titles, ensure_ascii=False, indent=0))
    for f in fixed:
        print("town fixed:", f, file=sys.stderr)
    print(json.dumps(left, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:3])
